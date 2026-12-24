"""The knowledge library: who counters whom, who works together, and why.

Three views share the page: looking up a hero, what has changed, and the owner's review.
Entries nobody has reviewed appear in the review alone, so that a proposal is never taken
for a proven counter.
"""

import logging
import sqlite3
from collections.abc import Callable, Iterable
from datetime import date
from enum import StrEnum
from html import escape
from itertools import groupby
from pathlib import Path

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QDesktopServices, QFontMetricsF, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import ANY, HeroIndex
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.draft.rules import Trust
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.book import Item, KnowledgeBook, Line
from draftiqe7.knowledge.entries import Confidence, KnowledgeError, Kind, Status, What, fingerprint
from draftiqe7.knowledge.filters import Filters, Ready, split
from draftiqe7.knowledge.reviews import Verdict
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.roster import RosterEntry, is_eligible
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader, element_colour
from draftiqe7.ui.cards import SIDE_COLOUR, HeroGrid, HeroTile, Spotlight, sized, write
from draftiqe7.ui.controls import Button, Empty, FadeLabel, NavBar, NoticeArea, colour, rounded
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import Blend, mix, reveal
from draftiqe7.ui.pictures import HeroPictures, empty_frame
from draftiqe7.ui.roster_page import NOT_OWNED, READINESS_LABELS
from draftiqe7.ui.saving import save_quietly
from draftiqe7.ui.theme import COLOURS, GAP, PAGE, RADIUS

log = logging.getLogger("draftiqe7")

FILTERS = "library_filters_{}"  # the setting that holds the filters of one profile
MOST_LINES = 300  # of the history on the screen at once
MOST = 16_777_215  # no limit, in Qt's words
# On very large screens. A plain setFont does not reach what the app's stylesheet has touched.
LARGE = """QWidget { font-size: 12pt; } QLabel#caption { font-size: 10pt; }
QLabel#heroName { font-size: 20pt; } QLineEdit#search { font-size: 15pt; }
FadeLabel { font-size: 18pt; }"""
READABLE = 1700  # wide enough for text; more would make the lines too long

TRUST = {  # what a label says, and its icon and colour
    Trust.VERIFIED: ("Verified in the game", "done", "accent"),
    Trust.OFFICIAL: ("Official source", "shield", "text"),
    Trust.COMMUNITY: ("Community sources", "paths", "text"),
    Trust.UNCERTAIN: ("Uncertain", "question", "muted"),
}
CONFIDENCE = {Confidence.HIGH: "High confidence", Confidence.MEDIUM: "Medium confidence",
              Confidence.LOW: "Low confidence"}
READY = {Ready.ANY: "Any readiness", Ready.DRAFT: "Can be drafted now",
         **{Ready(level.value): label for level, label in READINESS_LABELS.items()}}
LEAST = {None: "Any trust", Trust.VERIFIED: "Verified only", Trust.OFFICIAL: "Official or better",
         Trust.COMMUNITY: "Community or better"}


class Form(StrEnum):
    """The arrangement, found from the shape of the page."""

    SMALL = "small"  # one step at a time, the hero beside the entries
    PORTRAIT = "portrait"  # one step at a time, the hero above the entries
    STANDARD = "standard"  # the list beside the hero and the entries
    WIDE = "wide"  # list, hero and entries as three columns
    VERY_WIDE = "very wide"  # and all kinds of entries side by side instead of on tabs

    @property
    def in_steps(self) -> bool:
        return self in (Form.SMALL, Form.PORTRAIT)


def form_of(width: int, height: int) -> Form:
    if height > width:
        return Form.PORTRAIT
    if width >= 2500:
        return Form.VERY_WIDE
    if width >= 1500:
        return Form.WIDE
    return Form.STANDARD if width >= 1100 else Form.SMALL


class Section(StrEnum):
    COUNTERS = "Countered by"
    SYNERGIES = "Good with"
    TEAMS = "Compositions"
    STRONG = "Strong against"
    HISTORY = "History"


# Where each stands when all are side by side: row, column, and how many rows and columns.
_PLACES = {Section.COUNTERS: (0, 0, 2, 1), Section.SYNERGIES: (0, 1, 1, 1),
           Section.TEAMS: (1, 1, 1, 1), Section.STRONG: (0, 2, 1, 1),
           Section.HISTORY: (1, 2, 1, 1)}


# Words

def _quiet(text: str) -> str:
    return f"<span style='color:{COLOURS['muted']}'>{text}</span>"


def _heading(text: str) -> str:
    return f"<h4 style='color:{COLOURS['accent']}; margin:12px 0 3px 0'>{text}</h4>"


def _paragraph(text: str) -> str:
    return f"<p style='margin:3px 0'>{text}</p>"


def _plain(text: str) -> str:
    """Text from the file, never treated as markup, with its lines kept."""
    return escape(text).replace("\n", "<br>")


def _link(address: str, text: str) -> str:
    return (f"<a href='{escape(address)}' style='color:{COLOURS['accent_hover']}'>"
            f"{_plain(text)}</a>")


def _many(number: int, one: str, more: str = "") -> str:
    return f"{number} {one if number == 1 else more or f'{one}s'}"


def evidence(item: Item, book: KnowledgeBook, warned: bool = False) -> str:
    """Everything a claim stands on, as simple HTML. `warned`: the page has said what to check."""
    entry = item.entry
    parts = []
    if item.to_check and not warned:
        parts.append(_heading("Check again") + "".join(
            _paragraph(_plain(reason)) for reason in item.to_check))
    parts += [_heading("Why it works"), _paragraph(_plain(entry.why)),
              _heading("What it needs, and when it fails"),
              *(_paragraph(f"&bull; {_plain(limit)}") for limit in entry.limits),
              _heading("Skills it rests on")]
    for basis in entry.rests_on:
        skill = book.skill(basis.hero, basis.skill)
        name = f" ({escape(skill.name)})" if skill and skill.name else ""
        parts.append(_paragraph(
            f"&bull; Skill {basis.skill} of {escape(book.name(basis.hero))}{name}"))
    parts.append(_heading("Sources"))
    for source in entry.sources:
        published = f"published {source.published}" if source.published else "no date given"
        parts.append(_paragraph(
            f"{_link(source.url, source.name)}<br>{_plain(source.says)}<br>"
            + _quiet(f"Read on {source.seen}, {published}")))
    parts += [_heading("How sure it is"), _paragraph(_plain(
        f"{TRUST[item.trust][0]}. {CONFIDENCE[item.confidence]}. "
        + (f"Reviewed on {item.reviewed_on}. " if item.reviewed_on else "Not reviewed. ")
        + f"Compared with the game's texts on {entry.checked_on}, {entry.season}."))]
    if item.note:
        parts += [_heading("Your note"), _paragraph(_plain(item.note))]
    parts.append(_heading("History of this entry"))
    parts += [_paragraph(f"{_quiet(str(change.day))} {change.what.value.capitalize()}: "
                         f"{_plain(change.note)}") for change in entry.history]
    return "".join(parts)


def skill_texts(item: Item, book: KnowledgeBook) -> str:
    """The skills the entry rests on, as the installed hero data has them now."""
    parts = []
    for basis in item.entry.rests_on:
        skill = book.skill(basis.hero, basis.skill)
        name = f": {escape(skill.name)}" if skill and skill.name else ""
        parts.append(_heading(f"{escape(book.name(basis.hero))}, skill {basis.skill}{name}"))
        now = fingerprint(skill) if skill else None
        if now is None:
            parts.append(_paragraph("<b>The installed hero data has no text for this skill.</b> "
                                    "Compare it in the game before you approve."))
            continue
        same = now == basis.fingerprint
        parts.append(_paragraph(_quiet("The text the entry was checked with.") if same else
                                "<b>Not the text the entry was checked with.</b>"))
        parts.append(_paragraph(_plain(skill.description)))
    return "".join(parts)


def history(lines: Iterable[Line], book: KnowledgeBook) -> str:
    """Changes under their day, each leading to its entry."""
    parts = []
    for day, of_day in groupby(lines, key=lambda line: line.day):
        parts.append(_heading(str(day)))
        for line in of_day:
            item = line.item
            state = {Status.PROPOSED: "waits for review", Status.WITHDRAWN: "withdrawn"}.get(
                item.status, "check again" if item.check_again else "in use")
            parts.append(_paragraph(
                f"<b>{escape(line.what)}</b>: {_link(f'entry:{item.id}', item.entry.claim)} "
                f"{_quiet(f'({item.entry.kind.value}, {state})')}"
                + (f"<br>{_plain(line.note)}" if line.note else "")))
    return "".join(parts)


def worth_telling(line: Line) -> bool:
    """New proposals wait in the review. They are no news about what the library says."""
    return line.item.status is not Status.PROPOSED or line.what != What.ADDED.value.capitalize()


# Parts

class _Flow(QLayout):
    """Things in a row that go on in the next one, so that they never ask for much width."""

    def __init__(self, gap: int = 8) -> None:
        super().__init__()
        self._items: list = []
        self._gap = gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:
        shown = [item.sizeHint() for item in self._items if not item.isEmpty()]
        return QSize(sum(size.width() + self._gap for size in shown),
                     max((size.height() for size in shown), default=0))

    def minimumSize(self) -> QSize:
        result = QSize()
        for item in self._items:
            if not item.isEmpty():
                result = result.expandedTo(item.minimumSize())
        return result

    def _place(self, rect: QRect, move: bool) -> int:
        x, y, row = rect.x(), rect.y(), []
        high = 0

        def end_row() -> None:
            for item, left, size in row if move else ():  # on one line, in the middle of it
                item.setGeometry(QRect(QPoint(left, y + (high - size.height()) // 2), size))

        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint().boundedTo(QSize(max(1, rect.width()), 10_000))
            if row and x + size.width() > rect.x() + rect.width():
                end_row()
                x, y, row, high = rect.x(), y + high + self._gap, [], 0
            row.append((item, x, size))
            x, high = x + size.width() + self._gap, max(high, size.height())
        end_row()
        return y + high - rect.y()


def _row(*widgets: QWidget, gap: int = 8) -> QWidget:
    holder = QWidget()
    flow = _Flow(gap)
    holder.setLayout(flow)
    for widget in widgets:
        flow.addWidget(widget)
    policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    holder.setSizePolicy(policy)
    return holder


def _words(text: str = "", name: str = "") -> QLabel:
    """A label that wraps and never asks for a width, however long its words are."""
    label = QLabel(text, objectName=name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    label.setSizePolicy(policy)
    return label


class Tag(QWidget):
    """A short label with its own icon, for trust and for warnings."""

    def __init__(self, text: str, emblem: str, tone: str) -> None:
        super().__init__()
        self.text, self._emblem, self._tone = text, emblem, tone
        self.setAccessibleName(text)
        self.setToolTip(text)

    def sizeHint(self) -> QSize:
        metrics = QFontMetricsF(sized(self.font(), -0.5))
        return QSize(round(metrics.horizontalAdvance(self.text)) + 38, round(metrics.height()) + 8)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, self.sizeHint().height())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shape = rounded(box, box.height() / 2)
        painter.fillPath(shape, mix(colour("surface"), colour(self._tone), 0.09))
        painter.setPen(QPen(mix(colour("border"), colour(self._tone), 0.45), 1))
        painter.drawPath(shape)
        icons.draw(painter, self._emblem, QRectF(8, box.center().y() - 7, 14, 14),
                   colour(self._tone), 2)
        font = sized(self.font(), -0.5)
        write(painter, box.adjusted(27, (box.height() - QFontMetricsF(font).height()) / 2, -7, 0),
              self.text, font, colour(self._tone))


class HeroChip(QAbstractButton):
    """A hero inside an entry: face, name and what the player's roster says. Opens the hero."""

    FACE = 42

    def __init__(self, hero_id: str, name: str, hero: Hero | None, state: str, usable: bool,
                 side: Side, pictures: HeroPictures) -> None:
        super().__init__()
        self.hero_id, self.name, self.state, self.usable = hero_id, name, state, usable
        self._hero, self._side, self._pictures = hero, side, pictures
        self._hover = Blend(self)
        self.setAccessibleName(". ".join(filter(None, (name, state))))
        self.setAccessibleDescription("Look up this hero" if hero else "")
        self.setToolTip(self.accessibleName())
        self.setEnabled(hero is not None)
        if hero:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _fonts(self):
        return sized(self.font(), 0, True), sized(self.font(), -1)

    def sizeHint(self) -> QSize:
        name, small = map(QFontMetricsF, self._fonts())
        words = max(name.horizontalAdvance(self.name),
                    small.horizontalAdvance(self.state) + 20 * self.usable)
        lines = name.height() + (small.height() if self.state else 0)
        return QSize(round(min(300, max(80, words + 4))) + self.FACE + 24,
                     round(max(self.FACE, lines)) + 10)

    def minimumSizeHint(self) -> QSize:
        return QSize(self.FACE + 70, self.sizeHint().height())

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        tone = SIDE_COLOUR[self._side]
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS - 3)
        painter.fillPath(shape, mix(colour("window"), colour("hover"), self._hover.value))
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(QRectF(box.left(), box.top(), 3, box.height()), colour(tone))
        painter.restore()
        focus = self.hasFocus()
        painter.setPen(QPen(colour("secondary") if focus else mix(
            colour("border"), colour(tone), 0.25 + 0.5 * self._hover.value), 1.8 if focus else 1))
        painter.drawPath(shape)
        face = QRect(8, round(box.center().y() - self.FACE / 2), self.FACE, self.FACE)
        if self._hero is None:
            painter.drawPixmap(face, empty_frame())
        else:
            self._pictures.icon(self._hero).paint(painter, face)
            if self._hero.element:
                painter.setPen(QPen(colour("window"), 2))
                painter.setBrush(element_colour(self._hero.element))
                painter.drawEllipse(QRectF(face.right() - 9, face.bottom() - 9, 10, 10))
        name, small = self._fonts()
        high = QFontMetricsF(name).height() + (QFontMetricsF(small).height() if self.state else 0)
        words = QRectF(face.right() + 9, box.center().y() - high / 2,
                       box.right() - face.right() - 15, high)
        words.setTop(write(painter, words, self.name, name, colour("text")))
        if self.usable:
            icons.draw(painter, "done", QRectF(words.left(), words.top() + 1, 14, 14),
                       colour("accent"), 2)
            words.setLeft(words.left() + 19)
        write(painter, words, self.state, small, colour("accent" if self.usable else "muted"))


class EntryCard(QFrame):
    """One reviewed entry: the heroes, the claim, its limits and labels, then the evidence."""

    def __init__(self, item: Item, book: KnowledgeBook, groups: list[tuple[str, list[HeroChip]]],
                 also: str = "") -> None:
        super().__init__(objectName="panel")
        self.item = item
        self._book = book
        self.chips = [chip for _, chips in groups for chip in chips]
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 10, 12, 10)
        column.setSpacing(7)
        for caption, chips in groups:
            if caption:
                column.addWidget(QLabel(caption, objectName="caption"))
            column.addWidget(_row(*chips))
        self.claim = _words(item.entry.claim)
        column.addWidget(self.claim)
        if also:
            column.addWidget(_words(also, "muted"))
        column.addWidget(_words("Mind: " + " ".join(item.entry.limits), "muted"))
        words, emblem, tone = TRUST[item.trust]
        tags = [Tag(words, emblem, tone), Tag(CONFIDENCE[item.confidence], "balance", "muted"),
                Tag(f"Reviewed {item.reviewed_on}", "history", "muted")]
        if item.check_again:
            tags.insert(0, Tag("Check again: the game has changed", "report", "accent_hover"))
        self.tags = tags
        self.button = Button("Evidence", checkable=True)
        self.button.setAccessibleName(f"Evidence for: {item.entry.claim}")
        self.button.toggled.connect(self._open)
        column.addWidget(_row(*tags, self.button))
        self.setAccessibleName(f"{item.entry.claim} {'. '.join(tag.text for tag in tags)}")
        self.evidence: QLabel | None = None  # made when it is asked for

    def _open(self, shown: bool) -> None:
        if self.evidence is None:
            self.evidence = _words()
            self.evidence.setTextFormat(Qt.TextFormat.RichText)
            self.evidence.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextBrowserInteraction
                | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
            self.evidence.linkActivated.connect(lambda address: open_link(QUrl(address)))
            self.evidence.setText(evidence(self.item, self._book))
            self.layout().addWidget(self.evidence)
        self.evidence.setVisible(shown)


def open_link(address: QUrl) -> None:
    """A source opens in the player's browser, only when clicked. Nothing else is opened."""
    if address.scheme() == "https":
        QDesktopServices.openUrl(address)


def _browser(name: str) -> QTextBrowser:
    page = QTextBrowser(objectName="heroText")
    page.setOpenLinks(False)
    page.setAccessibleName(name)
    page.setMinimumSize(60, 90)
    return page


def _centred(content: QWidget) -> QWidget:
    """Text to be read, not stretched over a very wide window."""
    content.setMaximumWidth(READABLE)
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.addStretch(1)
    row.addWidget(content, 1000)
    row.addStretch(1)
    return holder


class _Column(QWidget):
    """One kind of entry about the hero, as cards that scroll."""

    looked_up = Signal(str)

    def __init__(self, section: Section) -> None:
        super().__init__()
        self.heading = QLabel(section.value.upper(), objectName="caption")
        self.empty = Empty("search")
        self.empty.setMinimumHeight(170)
        self.hidden = _words("", "muted")
        self.cards: list[EntryCard] = []
        body = QWidget(objectName="scrollBody")
        self._stack = QVBoxLayout(body)
        self._stack.setContentsMargins(0, 0, 4, 0)
        self._stack.setSpacing(10)
        self._stack.addWidget(self.empty, 1)
        self._stack.addWidget(self.hidden)
        self._stack.addStretch()
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(body)
        self.area.setMinimumSize(80, 80)
        self.area.setAccessibleName(section.value)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.heading)
        layout.addWidget(self.area, 1)

    def show_cards(self, cards: list[EntryCard], nothing: tuple[str, str], hidden: int) -> None:
        for card in self.cards:
            self._stack.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = cards
        previous = self.area
        for place, card in enumerate(cards):
            self._stack.insertWidget(place, card)
            for control in (*card.chips, card.button):
                QWidget.setTabOrder(previous, control)
                previous = control
            for chip in card.chips:
                chip.clicked.connect(lambda _=False, hero=chip.hero_id: self.looked_up.emit(hero))
        self.empty.say(*nothing)
        self.empty.setVisible(not cards)
        self.hidden.setText(
            f"{_many(hidden, 'more entry', 'more entries')} hidden by your filters.")
        self.hidden.setVisible(bool(cards and hidden))
        self.area.verticalScrollBar().setValue(0)


class _HeroHead(QFrame):
    """The hero that was looked up: artwork where there is room, and what is known."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__(objectName="panel")
        self._pictures = pictures
        self.art = Spotlight(pictures, art)
        self.art.setMaximumWidth(MOST)
        self.face = QLabel()
        self.name = _words("", "heroName")
        self.facts = _words("", "muted")
        self.known = _words()
        self.back = Button(icon("undo"), "Back", toolTip="Back (Esc)")
        self.back.setAccessibleName("Back")
        self.review = Button("Review now")
        self._layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(4)
        for widget in (self.name, self.facts, self.known):
            words.addWidget(widget)
        words.addWidget(_row(self.review, self.back))
        words.addStretch()
        self._layout.addWidget(self.art)
        self._layout.addWidget(self.face, 0, Qt.AlignmentFlag.AlignTop)
        self._layout.addLayout(words, 1)

    def show_hero(self, hero: Hero, known: str) -> None:
        self.art.show_hero(hero)
        self.face.setPixmap(self._pictures.icon(hero).pixmap(QSize(80, 80)))
        self.face.setAccessibleName(f"Portrait of {hero.name}")
        self.name.setText(hero.name)
        self.facts.setText(" · ".join((
            hero.element or "Unknown element", hero.hero_class or "Unknown class",
            "★" * hero.rarity if hero.rarity else "Unknown rarity")))
        self.known.setText(known)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.art.setMaximumHeight(max(200, round(self.width() * 2.1)))  # as tall as a figure

    def arrange(self, form: Form) -> None:
        tall = form in (Form.SMALL, Form.WIDE, Form.VERY_WIDE)  # a column of its own
        self._layout.setDirection(QBoxLayout.Direction.TopToBottom if tall
                                  else QBoxLayout.Direction.LeftToRight)
        self._layout.setStretch(0, 1 if tall else 0)
        self._layout.setStretch(2, 0 if tall else 1)
        self.art.setVisible(tall)
        for widget in (self.face, self.name, self.facts):  # the artwork has them written on it
            widget.setVisible(not tall)
        policy = QSizePolicy.Policy
        self.setSizePolicy(policy.Preferred, policy.Preferred if tall else policy.Maximum)


class _HeroModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[tuple[Hero, str]] = []

    def show(self, items: list[tuple[Hero, str]]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        hero, remark = self.items[index.row()]
        if role == HeroTile.HERO:
            return hero
        if role == HeroTile.REMARK:
            return remark
        if role == Qt.ItemDataRole.DisplayRole:
            return hero.name
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return ". ".join(filter(None, (hero.name, remark)))
        return None


class ReviewView(QWidget):
    """The owner's review: one entry at a time, everything it stands on in view."""

    changed = Signal(object)  # the KnowledgeBook after a decision or a note
    said = Signal(str)  # worth a short confirmation

    GUIDE = ("Does the claim follow from the skill texts and the sources? Approve it and the "
             "library shows it. Reject it and it is kept as withdrawn. When unsure, take Later. "
             "Every decision is saved at once, you can stop at any time, and Z takes back the "
             "last one.")

    def __init__(self, chip: Callable[[str, Side, str], HeroChip]) -> None:
        super().__init__()
        self._chip = chip
        self.book = KnowledgeBook()
        self.item: Item | None = None
        self._about: str | None = None  # a hero whose entries come first
        self._low = False  # no room for the guide once the owner knows how it works
        self._made: list[str] = []  # decided since the view was opened; these can be taken back

        self.progress = FadeLabel(14)
        self.progress.setMinimumHeight(28)
        self.guide = _words(self.GUIDE, "muted")
        self.export_button = Button("Export decisions", toolTip=(
            "Save your decisions and notes as a file, so that they can become part of the "
            "library in the next version"))
        self.export_button.clicked.connect(self._ask_export)

        self.panel = QFrame(objectName="panel")
        self._heroes = QVBoxLayout()
        self._heroes.setSpacing(6)
        self._holder: QWidget | None = None
        self.claim = _words()
        self.claim.setFont(sized(self.font(), 2, True))
        self._tags = QHBoxLayout()
        self._tag_row: QWidget | None = None
        self.notice = NoticeArea()
        self.evidence = _browser("Evidence")
        self.texts = _browser("Skill texts now")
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
        self.actions = _row(self.approve, self.reject, self.later, self.seen)
        self.empty = Empty("done")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(self.progress, 1)
        top.addWidget(self.export_button)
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

    def start(self, book: KnowledgeBook, about: str | None = None) -> None:
        self._about, self._made = about, []
        self.set_book(book)

    def set_book(self, book: KnowledgeBook, stay: str | None = None) -> None:
        """Show the entry to stay with, or the next one that waits."""
        self.book = book
        queue = sorted(book.to_review(), key=lambda item: self._about not in item.entry.named)
        self.item = (book.get(stay) if stay else None) or next(iter(queue), None)
        self._show(len(queue))

    def _show(self, left: int) -> None:
        item, book = self.item, self.book
        late = sum(book.put_off(waiting) for waiting in book.to_review())
        self.progress.setText(
            f"{left} to review" + (f", {late} of them put off" if late else "")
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
                 [self._chip(hero, Side.MINE, roles.get(hero, "")) for hero in entry.heroes])]
        if entry.against:
            rows.append(("AGAINST", [self._chip(hero, Side.THEIRS, roles.get(hero, ""))
                                     for hero in entry.against]))
        groups = []
        for caption, chips in rows:
            groups += [QLabel(caption, objectName="caption"), *chips]
        self._holder = self._swap(self._heroes, self._holder, _row(*groups))
        self.claim.setText(entry.claim)
        words, emblem, tone = TRUST[item.trust]
        state = ("Approved, but the game has changed", "report", "accent_hover") if (
            item.usable) else ("Proposal, not reviewed", "question", "accent_hover")
        self._tag_row = self._swap(self._tags, self._tag_row, _row(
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
        self.texts.setHtml(skill_texts(item, book))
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
            self.said.emit(f"{_many(many[0], 'decision')} exported")

    def arrange(self, form: Form) -> None:
        stacked = form is Form.PORTRAIT
        self.progress.setToolTip(self.GUIDE)
        self._low = form is Form.SMALL
        self.guide.setVisible(
            self.item is not None and not (self._low and bool(self.book.reviews.decisions)))
        self._pages.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                                 else QBoxLayout.Direction.LeftToRight)


class LibraryPage(QWidget):
    kept = Signal(str)  # something worth a short confirmation
    book_changed = Signal(object)  # the KnowledgeBook after the owner's decision

    def __init__(
        self,
        profiles: ProfileRepository,
        catalog: HeroCatalog,
        pictures: HeroPictures,
        art: ArtLoader,
        book: KnowledgeBook,
        problem: str | None = None,
        recall: Callable[[str], str | None] = lambda name: None,
        remember: Callable[[str, str], object] = lambda name, value: None,
        parent=None,
    ) -> None:
        """recall and remember read and write one setting, as AppSettings.get and set do."""
        super().__init__(parent)
        self._profiles, self._pictures, self._art = profiles, pictures, art
        self._recall, self._remember = recall, remember
        self._profile_id: int | None = None
        self._roster: dict[str, RosterEntry] = {}
        self._include_built = False
        self.filters = Filters()
        self.hero_id: str | None = None
        self.opened = False  # whether a hero covers the list, where there is room for one only
        self._trail: list[str] = []  # heroes looked up before, for the way back
        self.form = Form.STANDARD
        self._stale = set(Section)  # sections not filled yet for this hero

        # Views
        self.view_buttons = {name: Button(text, checkable=True) for name, text in (
            ("heroes", "Heroes"), ("changes", "What changed"), ("review", "Review"))}
        group = QButtonGroup(self)
        for name, button in self.view_buttons.items():
            group.addButton(button)
            button.clicked.connect(lambda _=False, n=name: self.open_view(n))
        self.notice = NoticeArea()
        self.views = QStackedWidget()
        self.review = ReviewView(self._chip)
        self.review.changed.connect(self._take_book)
        self.review.said.connect(self.kept)
        self.changes = _browser("What changed in the library")
        self.changes.anchorClicked.connect(self._follow_link)
        self._views = {"heroes": self._build_heroes(), "changes": self.changes,
                       "review": self.review}
        for name, view in self._views.items():
            self.views.addWidget(view if name == "heroes" else _centred(view))
        self.credit = _words("", "muted")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        layout.addWidget(_row(*self.view_buttons.values()))
        layout.addWidget(self.notice)
        layout.addWidget(self.views, 1)
        layout.addWidget(self.credit)
        self.set_data(catalog, book, problem)
        self.open_view("heroes")
        self._arrange()

        for key, action in ((Qt.Key.Key_Escape, self.go_back), ("Alt+Left", self.go_back),
                            ("Ctrl+F", self._to_search)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    def _build_heroes(self) -> QWidget:
        # Finding a hero
        self.search = QLineEdit(placeholderText="Look up a hero", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Hero name")
        self.search.setMinimumWidth(100)
        self.search.textChanged.connect(self._type)
        self.search.installEventFilter(self)
        self._boxes: dict[str, QComboBox] = {}
        self._values: dict[str, list] = {}  # what the lines of each box stand for
        for name, label in (("element", "element"), ("hero_class", "class"),
                            ("ready", "readiness of your heroes"), ("trust", "trust")):
            box = QComboBox()
            box.setAccessibleName(f"Filter by {label}")
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            box.setMinimumContentsLength(6)
            box.currentIndexChanged.connect(self._read_filters)
            self._boxes[name], self._values[name] = box, []
        self.owned = QCheckBox("Heroes I own")
        self.owned.setToolTip("Only entries whose other heroes are in your roster")
        self.owned.toggled.connect(self._read_filters)
        self.clear_button = Button(icon("close"), "Clear filters")
        self.clear_button.clicked.connect(self.clear_filters)
        self.model = _HeroModel()
        self.grid = HeroGrid(self._pictures, self._art)
        self.grid.setAccessibleName("Heroes in the library")
        self.grid.setModel(self.model)
        self.grid.setMinimumWidth(140)
        self.grid.clicked.connect(self._open_index)
        self.grid.activated.connect(self._open_index)
        # Waits for a pause, so that heroes only passed over are not drawn.
        self._pause = QTimer(self, singleShot=True, interval=150)
        self._pause.timeout.connect(self._follow_grid)
        self.grid.selectionModel().currentChanged.connect(lambda *_: self._pause.start())
        self.no_hero = Empty("search")
        self.finder = QWidget()
        column = QVBoxLayout(self.finder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.search)
        column.addWidget(_row(self._boxes["element"], self._boxes["hero_class"]))
        column.addWidget(self.grid, 1)
        column.addWidget(self.no_hero, 1)
        return self._build_entries()

    def _build_entries(self) -> QWidget:
        # What is known about the hero
        self.head = _HeroHead(self._pictures, self._art)
        self.head.back.clicked.connect(self.go_back)
        self.head.review.clicked.connect(lambda: self.open_review(self.hero_id))
        self.tabs = NavBar()
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setAccessibleName("Kinds of entries")
        for section in Section:
            self.tabs.addTab(section.value)
        self.tabs.currentChanged.connect(lambda _: self._fit_sections(moving=True))
        self.sections: dict[Section, QWidget] = {}
        self._sections = QGridLayout()
        self._sections.setSpacing(GAP)
        for section in Section:
            if section is Section.HISTORY:
                self.history = _browser("History of this hero")
                self.history.anchorClicked.connect(self._follow_link)
                self.history_heading = QLabel("HISTORY", objectName="caption")
                widget = QWidget()
                column = QVBoxLayout(widget)
                column.setContentsMargins(0, 0, 0, 0)
                column.setSpacing(6)
                column.addWidget(self.history_heading)
                column.addWidget(self.history, 1)
            else:
                widget = _Column(section)
                widget.looked_up.connect(self.look_up)
            self.sections[section] = widget
            self._sections.addWidget(widget, *_PLACES[section])
        self.entries = QWidget()
        column = QVBoxLayout(self.entries)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.tabs)
        column.addWidget(_row(self.owned, self._boxes["ready"], self._boxes["trust"],
                              self.clear_button))
        column.addLayout(self._sections, 1)
        self.nobody = Empty("search")

        view = QWidget()
        self._body = QGridLayout(view)
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(GAP)
        for place, part in enumerate((self.finder, self.head, self.entries, self.nobody)):
            self._body.addWidget(part, 0, place)
        return view

    # Data

    def set_data(self, catalog: HeroCatalog, book: KnowledgeBook,
                 problem: str | None = None) -> None:
        """Use this hero data and these entries, at the start and after an update."""
        self._catalog = catalog
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)
        self.book = book
        for name, label, values, unknown in (
            ("element", "Any element", catalog.elements, "Unknown element"),
            ("hero_class", "Any class", catalog.classes, "Unknown class"),
            ("ready", None, READY, None), ("trust", None, LEAST, None)):
            if label:
                lines = [(label, ANY), *((value, value) for value in values)]
                if any(getattr(hero, name) is None for hero in catalog.heroes):
                    lines.append((unknown, None))
            else:
                lines = [(text, value) for value, text in values.items()]
            box = self._boxes[name]
            box.blockSignals(True)
            box.clear()
            box.addItems([text for text, _ in lines])
            box.blockSignals(False)
            self._values[name] = [value for _, value in lines]
        if problem:
            self.notice.say(problem, "warning")
        else:
            self.notice.hide()
        self._trail = [hero for hero in self._trail if hero in self._heroes]
        if self.hero_id not in self._heroes:
            self.hero_id, self.opened = None, False
        self._load_filters()
        self.review.start(book)
        self._show_book()

    def _take_book(self, book: KnowledgeBook) -> None:
        """After a decision or a note in the review."""
        self.book = book
        self._show_book()
        self.book_changed.emit(book)

    def _show_book(self) -> None:
        waiting = len(self.book.to_review())
        self.view_buttons["review"].setText(f"Review ({waiting})" if waiting else "Review")
        used = sum(item.usable for item in self.book.items)
        flagged = sum(item.usable and item.check_again for item in self.book.items)
        self.credit.setText(
            f"{_many(used, 'reviewed entry', 'reviewed entries')}"
            + (f", {flagged} to check again" if flagged else "")
            + ". Texts of our own, each with links to its sources. Unreviewed proposals are "
              "shown in Review only.")
        self._show_changes()
        self._show_heroes()
        self._show_hero()

    def _show_changes(self) -> None:
        lines = [line for line in self.book.changes() if worth_telling(line)]
        text = history(lines[:MOST_LINES], self.book)
        if len(lines) > MOST_LINES:
            text += _paragraph(_quiet(f"{len(lines) - MOST_LINES} older changes are not shown."))
        self.changes.setHtml(text or _paragraph(
            "Nothing has been added, corrected or withdrawn yet. New proposals wait in Review."))

    # Profile and roster

    def load(self, profile_id: int):
        """Read everything this screen shows for a profile."""
        return self._profiles.get(profile_id), self._profiles.roster(profile_id)

    def show_profile(self, profile_id: int, loaded=None) -> None:
        profile, self._roster = loaded or self.load(profile_id)
        self._profile_id, self._include_built = profile_id, profile.include_built
        self._load_filters()
        self._show_heroes()
        self._show_hero()

    def roster_changed(self) -> None:
        if self._profile_id is None:
            return
        try:
            profile, self._roster = self.load(self._profile_id)
            self._include_built = profile.include_built
        except sqlite3.Error:
            log.warning("Could not reread the roster", exc_info=True)
        self._show_hero()

    def _state(self, hero_id: str) -> tuple[str, bool]:
        """What the player's roster says about a hero, and whether it can be drafted now."""
        entry = self._roster.get(hero_id)
        if entry is None:
            return NOT_OWNED, False
        usable = is_eligible(entry, include_built=self._include_built)
        return ("Unavailable" if entry.unavailable else READINESS_LABELS[entry.readiness]), usable

    def _chip(self, hero_id: str, side: Side, role: str = "") -> HeroChip:
        hero = self._heroes.get(hero_id)
        state, usable = self._state(hero_id)
        if hero is None:
            state, usable = "Not in the installed hero data", False
        elif side is Side.THEIRS:  # the player's roster says nothing about the opponent's
            state, usable = "", False
        return HeroChip(hero_id, self.book.name(hero_id), hero,
                        " · ".join(filter(None, (role, state))), usable, side, self._pictures)

    # Filters

    def _load_filters(self) -> None:
        text = None
        if self._profile_id is not None:
            try:
                text = self._recall(FILTERS.format(self._profile_id))
            except sqlite3.Error:
                log.warning("The filters could not be read", exc_info=True)
        self._set_filters(Filters.from_text(text, self._catalog))

    def _set_filters(self, filters: Filters) -> None:
        self.filters = filters
        for name, box in self._boxes.items():
            box.blockSignals(True)
            box.setCurrentIndex(max(0, next(
                (place for place, value in enumerate(self._values[name])
                 if value is getattr(filters, name) or value == getattr(filters, name)), 0)))
            box.blockSignals(False)
        self.owned.blockSignals(True)
        self.owned.setChecked(filters.owned)
        self.owned.blockSignals(False)
        self.clear_button.setVisible(filters.active)

    def _read_filters(self) -> None:
        self._change_filters(Filters(owned=self.owned.isChecked(), **{
            name: self._values[name][box.currentIndex()] for name, box in self._boxes.items()}))

    def clear_filters(self) -> None:
        self._change_filters(Filters())

    def _change_filters(self, filters: Filters) -> None:
        if self._profile_id is not None:
            save_quietly(lambda: self._remember(
                FILTERS.format(self._profile_id), filters.to_text()))
        self._set_filters(filters)
        self._show_heroes()
        self._show_hero()

    # Finding a hero

    def _type(self) -> None:
        """The best match is shown at once, so that typing a name is enough."""
        self._show_heroes()
        if self.search.text().strip() and self.model.items:
            self.grid.setCurrentIndex(self.model.index(0))
            self.grid.scrollToTop()

    def _show_heroes(self) -> None:
        typed = self.search.text().strip()
        wanted = {hero.id for hero in self._index.search(
            element=self.filters.element, hero_class=self.filters.hero_class)}
        known = self.book.known_heroes()
        proposed = {hero for item in self.book.items if item.status is Status.PROPOSED
                    for hero in item.entry.named}
        found = [(hero, "" if hero.id in known else
                  "Not reviewed" if hero.id in proposed else "No entry yet")
                 for _, hero in self._index.best_first(typed) if hero.id in wanted]
        if not typed:
            found.sort(key=lambda entry: bool(entry[1]))
        self.model.show(found)
        self.grid.setVisible(bool(found))
        self.no_hero.setVisible(not found)
        if not self._heroes:
            self.no_hero.say("No heroes yet", "Use Import hero data to add them.")
        else:
            self.no_hero.say(f"No hero fits “{typed}”" if typed else "No hero fits the filters",
                             "Check the spelling and the filters above.")
        self._mark()

    def _mark(self) -> None:
        """Mark the hero that is shown in the list, if the list has it."""
        for row, (hero, _) in enumerate(self.model.items):
            if hero.id == self.hero_id:
                self.grid.setCurrentIndex(self.model.index(row))
                self.grid.scrollTo(self.model.index(row))
                return
        self.grid.setCurrentIndex(QModelIndex())

    def _follow_grid(self) -> None:
        index = self.grid.currentIndex()
        if index.isValid() and not self.form.in_steps:
            self._choose(self.model.items[index.row()][0].id)

    def _open_index(self, index: QModelIndex) -> None:
        if index.isValid():
            self.open_hero(self.model.items[index.row()][0].id)

    def _choose(self, hero_id: str) -> None:
        if hero_id != self.hero_id:
            self.hero_id = hero_id
            self._trail.clear()
            self._show_hero()

    def open_hero(self, hero_id: str) -> None:
        """Show what is known about a hero, in place of the list where there is one step."""
        self._pause.stop()
        self._choose(hero_id)
        self._mark()
        if self.form.in_steps and not self.opened:
            self.opened = True
            self._arrange()
            self._focus_entries()
            reveal(self._views["heroes"])

    def look_up(self, hero_id: str) -> None:
        """Go on to a hero named in an entry. Back leads to the one before."""
        if hero_id == self.hero_id:
            return
        if self.hero_id is not None:
            self._trail.append(self.hero_id)
        self._pause.stop()
        self.hero_id, self.opened = hero_id, True
        self._mark()
        self._show_hero()
        self._arrange()
        self._focus_entries()

    def go_back(self) -> None:
        """One step: to the heroes, to the hero before, to the list, to an empty search."""
        if self.views.currentIndex() != 0:
            self.open_view("heroes")
        elif self._trail:
            self.hero_id = self._trail.pop()
            self._mark()
            self._show_hero()
            self._focus_entries()
        elif self.form.in_steps and self.opened:
            self.opened = False
            self._arrange()
            self.grid.setFocus()
            reveal(self._views["heroes"])
        else:
            self.search.clear()
            self.search.setFocus()
        self._fit_back()

    def _focus_entries(self) -> None:
        first = self.sections[Section.COUNTERS].area
        (first if self.tabs.isHidden() else self.tabs).setFocus()

    def _to_search(self) -> None:
        self.open_view("heroes")
        if self.form.in_steps and self.opened:
            self.opened = False
            self._arrange()
        self.search.setFocus()
        self.search.selectAll()

    # Showing a hero

    def _fit_back(self) -> None:
        self.head.back.setVisible(bool(self._trail) or self.form.in_steps)

    def _show_hero(self) -> None:
        hero = self._heroes.get(self.hero_id)
        self._stale = set(Section)
        self._show_parts()
        if hero is None:
            self.nobody.say("Choose a hero", "Type a name, or click a hero in the list. "
                            "Those with reviewed entries come first.")
            return
        waiting = len(self.book.waiting(hero.id))
        found = {section: self._found(section) for section in Section
                 if section is not Section.HISTORY}
        state, usable = self._state(hero.id)
        lines = [f"Your roster: {state}{' (can be drafted now)' if usable else ''}"]
        if waiting:
            lines.append(f"{_many(waiting, 'proposal')} not reviewed yet")
        if hero.changes:
            lines.append(f"Last known balance change: {hero.changes[-1]}")
        self.head.show_hero(hero, "\n".join(lines))
        self.head.review.setVisible(bool(waiting))
        for place, section in enumerate(Section):
            many = len(found.get(section, ()))
            self.tabs.setTabText(place, f"{section.value} ({many})" if many else section.value)
        self._fit_back()
        self._fit_sections()

    def _found(self, section: Section) -> list[Item]:
        ask = {Section.COUNTERS: self.book.counters_to, Section.SYNERGIES: self.book.good_with,
               Section.TEAMS: lambda hero: self.book.compositions([hero]),
               Section.STRONG: self.book.strong_against}
        return ask[section](self.hero_id)

    def _fit_sections(self, moving: bool = False) -> None:
        """Show the chosen section, or all, and fill what is in view."""
        together = self._together()
        chosen = list(Section)[max(0, self.tabs.currentIndex())]
        self.tabs.setVisible(not together)
        for section, widget in self.sections.items():
            widget.setVisible(together or section is chosen)
            heading = self.history_heading if section is Section.HISTORY else widget.heading
            heading.setVisible(together)
            if (together or section is chosen) and section in self._stale and self.hero_id:
                self._stale.discard(section)
                self._fill(section)
        if moving:
            reveal(self.sections[chosen], slide=4)

    def _fill(self, section: Section) -> None:
        hero_id = self.hero_id
        if section is Section.HISTORY:
            lines = [line for line in self.book.changes()
                     if hero_id in line.item.entry.named and worth_telling(line)]
            days = self._heroes[hero_id].changes
            self.history.setHtml(
                (history(lines[:MOST_LINES], self.book)
                 or _paragraph("No entry about this hero has been added, corrected or withdrawn."))
                + _heading("Known balance changes of the hero")
                + _paragraph("Unknown" if days is None else
                             ", ".join(str(day) for day in reversed(days)) or "None listed"))
            return
        items = self._found(section)
        shown, hidden = split(
            items, self.filters, hero_id, self._roster, self._include_built)
        self.sections[section].show_cards(
            [self._card(item, section) for item in shown],
            self._nothing(section, hidden), hidden)

    def _nothing(self, section: Section, hidden: int) -> tuple[str, str]:
        if hidden:
            return (f"{_many(hidden, 'entry', 'entries')} hidden by your filters",
                    "Change the filters above, or clear them.")
        name = self.book.name(self.hero_id)
        waiting = len(self.book.waiting(self.hero_id))
        what = {Section.COUNTERS: "No reviewed counter", Section.SYNERGIES: "No reviewed synergy",
                Section.TEAMS: "No reviewed composition",
                Section.STRONG: "No reviewed entry"}[section]
        return what, (
            f"{_many(waiting, 'proposal')} about {name} can be reviewed. Until then nothing "
            "is claimed here." if waiting else
            f"There is no evidence here about {name} yet, so nothing is claimed.")

    def _card(self, item: Item, section: Section) -> EntryCard:
        entry, roles, hero_id = item.entry, dict(item.entry.roles), self.hero_id

        def chips(heroes: Iterable[str], side: Side) -> list[HeroChip]:
            return [self._chip(hero, side, roles.get(hero, "")) for hero in heroes]
        partners = item.partners(hero_id)
        also = ""
        if section is Section.STRONG:
            groups = [("", chips(entry.against, Side.THEIRS))]
            if partners:
                groups.append(("TOGETHER WITH", chips(partners, Side.MINE)))
        else:
            together = section is Section.COUNTERS and len(partners) > 1
            groups = [("TOGETHER" if together else "", chips(partners, Side.MINE))]
            others = [self.book.name(hero) for hero in entry.against if hero != hero_id]
            also = f"Also against {', '.join(others)}." if others else ""
        return EntryCard(item, self.book, groups, also)

    # Views

    def open_view(self, name: str) -> None:
        self.view_buttons[name].setChecked(True)
        place = list(self._views).index(name)
        if self.views.currentIndex() != place:
            self.review.keep_note()
            self.views.setCurrentIndex(place)
            reveal(self.views)
            if name == "review":
                self.review.start(self.book)
                self.review.evidence.setFocus()

    def open_review(self, hero_id: str | None = None) -> None:
        """The review, beginning with what is proposed about this hero."""
        self.open_view("review")
        self.review.start(self.book, hero_id)

    def open_entry(self, entry_id: str) -> None:
        """Show an entry where it belongs: with its hero, or in the review while it waits."""
        item = self.book.get(entry_id)
        if item is None:
            return
        if item.status is Status.PROPOSED:
            self.open_view("review")
            self.review.start(self.book)
            self.review.set_book(self.book, stay=entry_id)
            return
        hero_id = next((hero for hero in (*item.entry.against, *item.entry.heroes)
                        if hero in self._heroes), None)
        if hero_id is None:
            return
        section = Section.HISTORY if not item.usable else {
            Kind.COUNTER: Section.COUNTERS if hero_id in item.entry.against else Section.STRONG,
            Kind.SYNERGY: Section.SYNERGIES, Kind.COMPOSITION: Section.TEAMS}[item.entry.kind]
        self.open_view("heroes")
        self.open_hero(hero_id)
        self.tabs.setCurrentIndex(list(Section).index(section))

    def _follow_link(self, address: QUrl) -> None:
        if address.scheme() == "entry":
            self.open_entry(address.path())
        else:
            open_link(address)

    def private(self) -> list[QWidget]:
        """Everything that may show the owner's own words, to be hidden in a problem report."""
        found = [self.review.note]
        if self.review.item is not None and self.review.item.note:
            found.append(self.review.evidence)
        if any(decision.note for decision in self.book.reviews.decisions):
            found += [self.changes, self.history]
        for section, widget in self.sections.items():
            if section is not Section.HISTORY:
                found += [card.evidence for card in widget.cards
                          if card.evidence is not None and card.item.note]
        return found

    # Layout

    def minimumSizeHint(self) -> QSize:
        """What the smallest arrangement needs. That of now may need more, and must not keep
        the window, which all pages share, from becoming small again."""
        return super().minimumSizeHint().boundedTo(QSize(600, 470))

    def _together(self) -> bool:
        return self.form is Form.VERY_WIDE or (
            self.form is Form.PORTRAIT and self.width() >= 1400)

    def _show_parts(self) -> None:
        steps, hero = self.form.in_steps, self.hero_id is not None
        self.finder.setVisible(not (steps and self.opened and hero))
        shown = hero and (not steps or self.opened)
        self.head.setVisible(shown)
        self.entries.setVisible(shown)
        self._body.removeWidget(self.nobody)  # even hidden it would disturb the columns
        if not steps and not hero:
            self._body.addWidget(self.nobody, 0, 1, 2, 2)
        self.nobody.setVisible(not steps and not hero)

    def _arrange(self) -> None:
        """Every shape has a layout made for it. Nothing is only stretched or squeezed."""
        form, body = self.form, self._body
        for part in (self.finder, self.head, self.entries, self.nobody):
            body.removeWidget(part)
        # place, and the least and most width of the list and of the hero
        if form.in_steps:
            body.addWidget(self.finder, 0, 0, 2, 2)
            if form is Form.PORTRAIT:
                body.addWidget(self.head, 0, 0, 1, 2)
                body.addWidget(self.entries, 1, 0, 1, 2)
            else:
                body.addWidget(self.head, 0, 0, 2, 1)
                body.addWidget(self.entries, 0, 1, 2, 1)
            shares, finder, head = (28, 72, 0), (0, MOST), (
                (0, MOST) if form is Form.PORTRAIT else (190, 260))
        elif form is Form.STANDARD:
            body.addWidget(self.finder, 0, 0, 2, 1)
            body.addWidget(self.head, 0, 1)
            body.addWidget(self.entries, 1, 1)
            shares, finder, head = (30, 70, 0), (260, 420), (0, MOST)
        else:
            for place, part in enumerate((self.finder, self.head, self.entries)):
                body.addWidget(part, 0, place, 2, 1)
            shares = (30, 20, 50) if form is Form.WIDE else (24, 14, 62)
            finder, head = (300, 1100), (260, 520)
        for column, share in enumerate(shares):
            body.setColumnStretch(column, share)
        body.setRowStretch(0, 0)
        body.setRowStretch(1, 1)
        for part, (least, most) in ((self.finder, finder), (self.head, head)):
            part.setMinimumWidth(least)
            part.setMaximumWidth(most)
        self.head.arrange(form)
        self.review.arrange(form)
        self._show_parts()
        self._fit_back()
        self._fit_sections()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        form = form_of(self.width(), self.height())
        before = self._together()
        if form is not self.form or before == self.tabs.isVisibleTo(self):
            self.form = form
            self._arrange()
        # On a very large screen text and tiles take a step up in size too.
        large = min(self.width(), self.height()) >= 1300 and max(
            self.width(), self.height()) >= 2300
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE if large else "")
            self.grid.fit()

    def eventFilter(self, watched, event) -> bool:
        """From the search field, the arrow keys move in the list and Enter opens the hero."""
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._open_index(self.grid.currentIndex())
                return True
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.grid.event(event)
                return True
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.views.currentIndex() == 0 and not self.opened:
            self.search.setFocus()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.review.keep_note()
