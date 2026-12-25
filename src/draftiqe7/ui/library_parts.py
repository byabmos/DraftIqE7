"""What the pages of the knowledge library are made of: labels, hero chips, cards, texts."""

from collections.abc import Callable, Iterable
from enum import StrEnum
from html import escape
from itertools import groupby

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.draft.rules import Trust
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.book import Item, KnowledgeBook, Line
from draftiqe7.knowledge.entries import Basis, Confidence, Status, fingerprint
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.art import element_colour
from draftiqe7.ui.cards import SIDE_COLOUR, sized, write
from draftiqe7.ui.controls import Button, colour, rounded
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.pictures import HeroPictures, empty_frame
from draftiqe7.ui.theme import COLOURS, RADIUS, retidy

MOST = 16_777_215  # no limit, in Qt's words
READABLE = 1700  # wide enough for text; more would make the lines too long

TRUST = {  # what a label says, and its icon and colour
    Trust.VERIFIED: ("Verified in the game", "done", "accent"),
    Trust.OFFICIAL: ("Official source", "shield", "text"),
    Trust.COMMUNITY: ("Community sources", "paths", "text"),
    Trust.UNCERTAIN: ("Uncertain", "question", "muted"),
}
CONFIDENCE = {Confidence.HIGH: "High confidence", Confidence.MEDIUM: "Medium confidence",
              Confidence.LOW: "Low confidence"}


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


def quiet(text: str) -> str:
    return f"<span style='color:{COLOURS['muted']}'>{text}</span>"


def headline(text: str) -> str:
    return f"<h4 style='color:{COLOURS['accent']}; margin:12px 0 3px 0'>{text}</h4>"


def paragraph(text: str) -> str:
    return f"<p style='margin:3px 0'>{text}</p>"


def plain(text: str) -> str:
    """Text from the file, never treated as markup, with its lines kept."""
    return escape(text).replace("\n", "<br>")


def link_to(address: str, text: str) -> str:
    return (f"<a href='{escape(address)}' style='color:{COLOURS['accent_hover']}'>"
            f"{plain(text)}</a>")


def counted(number: int, one: str, more: str = "") -> str:
    return f"{number} {one if number == 1 else more or f'{one}s'}"


def evidence(item: Item, book: KnowledgeBook, warned: bool = False) -> str:
    """Everything a claim stands on, as simple HTML. `warned`: the page has said what to check."""
    entry = item.entry
    parts = []
    if item.to_check and not warned:
        parts.append(headline("Check again") + "".join(
            paragraph(plain(reason)) for reason in item.to_check))
    parts += [headline("Why it works"), paragraph(plain(entry.why)),
              headline("What it needs, and when it fails"),
              *(paragraph(f"&bull; {plain(limit)}") for limit in entry.limits),
              headline("What it rests on")]
    for basis in entry.rests_on:
        parts.append(paragraph(f"&bull; {escape(name_of(basis, book))}"))
    parts.append(headline("Sources"))
    for source in entry.sources:
        published = f"published {source.published}" if source.published else "no date given"
        parts.append(paragraph(
            f"{link_to(source.url, source.name)}<br>{plain(source.says)}<br>"
            + quiet(f"Read on {source.seen}, {published}")))
    parts += [headline("How sure it is"), paragraph(plain(
        f"{TRUST[item.trust][0]}. {CONFIDENCE[item.confidence]}. "
        + (f"Checked by us on {item.reviewed_on}. " if item.reviewed_on else "Not checked yet. ")
        + f"Compared with the game's texts on {entry.checked_on}, {entry.season}."))]
    if item.note:
        parts += [headline("Your note"), paragraph(plain(item.note))]
    parts.append(headline("History of this entry"))
    parts += [paragraph(f"{quiet(str(change.day))} {change.what.value.capitalize()}: "
                         f"{plain(change.note)}") for change in entry.history]
    return "".join(parts)


def name_of(basis: Basis, book: KnowledgeBook) -> str:
    """Of the skill or the effect a claim rests on."""
    if basis.effect:
        return f"Effect: {basis.effect}"
    skill = book.text(basis)
    return f"{book.name(basis.hero)}, skill {basis.skill}" + (
        f": {skill.name}" if skill and skill.name else "")


def texts_now(item: Item, book: KnowledgeBook) -> str:
    """The skills and effects the entry rests on, as the installed hero data has them now."""
    parts = []
    for basis in item.entry.rests_on:
        text = book.text(basis)
        parts.append(headline(escape(name_of(basis, book))))
        now = fingerprint(text)
        if now is None:
            parts.append(paragraph("<b>The installed hero data has no text for this.</b> "
                                    "Compare it in the game before you approve."))
            continue
        same = now == basis.fingerprint
        parts.append(paragraph(quiet("The text the entry was checked with.") if same else
                                "<b>Not the text the entry was checked with.</b>"))
        parts.append(paragraph(plain(text.description)))
    return "".join(parts)


def history(lines: Iterable[Line], book: KnowledgeBook) -> str:
    """Changes under their day, each leading to its entry."""
    parts = []
    for day, of_day in groupby(lines, key=lambda line: line.day):
        parts.append(headline(str(day)))
        for line in of_day:
            item = line.item
            state = "withdrawn" if item.status is Status.WITHDRAWN else (
                "check again" if item.check_again else "in use")
            # What was decided about another wording must not be read as a decision about this one.
            claim = item.entry.claim if line.same else "an earlier version of an entry"
            parts.append(paragraph(
                f"<b>{escape(line.what)}</b>: {link_to(f'entry:{item.id}', claim)} "
                f"{quiet(f'({item.entry.kind.value}, {state})')} "
                f"{link_to(f'review:{item.id}', 'Review again')}"
                + (f"<br>{plain(line.note)}" if line.note else "")))
    return "".join(parts)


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

    centred = False

    def set_centred(self, on: bool) -> None:
        if on != self.centred:
            self.centred = on
            self.invalidate()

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
            spare = rect.x() + rect.width() - (row[-1][1] + row[-1][2].width()) if row else 0
            more = max(0, spare // 2) if self.centred else 0
            for item, left, size in row if move else ():  # on one line, in the middle of it
                item.setGeometry(QRect(QPoint(left + more, y + (high - size.height()) // 2), size))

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


def row_of(*widgets: QWidget, gap: int = 8) -> QWidget:
    holder = QWidget()
    flow = _Flow(gap)
    holder.setLayout(flow)
    for widget in widgets:
        flow.addWidget(widget)
    policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    policy.setHeightForWidth(True)
    holder.setSizePolicy(policy)
    return holder


def wrapped(text: str = "", name: str = "") -> QLabel:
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
                 review: Callable[[str], object], also: str = "") -> None:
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
            column.addWidget(row_of(*chips))
        self.claim = wrapped(item.entry.claim)
        column.addWidget(self.claim)
        if also:
            column.addWidget(wrapped(also, "muted"))
        column.addWidget(wrapped("Mind: " + " ".join(item.entry.limits), "muted"))
        words, emblem, tone = TRUST[item.trust]
        tags = [Tag(words, emblem, tone), Tag(CONFIDENCE[item.confidence], "balance", "muted"),
                Tag(f"Checked {item.reviewed_on}", "history", "muted")]
        if item.check_again:
            tags.insert(0, Tag("Check again: the game has changed", "report", "accent_hover"))
        self.tags = tags
        self.button = Button("Evidence", checkable=True)
        self.button.setAccessibleName(f"Evidence for: {item.entry.claim}")
        self.button.toggled.connect(self._open)
        self.again = Button("Review again", toolTip="Look at it once more and decide anew")
        self.again.setAccessibleName(f"Review again: {item.entry.claim}")
        self.again.clicked.connect(lambda: review(item.id))
        column.addWidget(row_of(*tags, self.button, self.again))
        self.setAccessibleName(f"{item.entry.claim} {'. '.join(tag.text for tag in tags)}")
        self.evidence: QLabel | None = None  # made when it is asked for
        retidy(self)

    def _open(self, shown: bool) -> None:
        if self.evidence is None:
            self.evidence = wrapped()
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


def browser(name: str) -> QTextBrowser:
    page = QTextBrowser(objectName="heroText")
    page.setOpenLinks(False)
    page.setAccessibleName(name)
    page.setMinimumSize(60, 90)
    return page


def centred(content: QWidget) -> QWidget:
    """Text to be read, not stretched over a very wide window."""
    content.setMaximumWidth(READABLE)
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.addStretch(1)
    row.addWidget(content, 1000)
    row.addStretch(1)
    return holder
