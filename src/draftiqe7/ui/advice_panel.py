"""The coach's advice on the draft screen: cards for the suggestions, and why.

It only shows an Advice. What to do with a click is decided by the draft screen.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from html import escape

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QFontMetricsF, QLinearGradient, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QBoxLayout,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.coach.model import (
    Advice,
    Basis,
    Go,
    Likely,
    Note,
    Point,
    Reason,
    Spot,
    StyleGuess,
    Suggestion,
    Threat,
)
from draftiqe7.draft.state import Kind
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.cards import lines_of, sized, write
from draftiqe7.ui.controls import Button, FadeLabel, colour, rounded
from draftiqe7.ui.fight_view import (
    LINES,
    PLACES,
    SPOT_WORDS,
    lines_of_plan,
    says_something,
)
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import NORMAL, Blend, mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import COLOURS, GAP, RADIUS

SHORT = {Basis.REVIEWED: "Reviewed", Basis.OBSERVED: "Observed", Basis.RULE: "Draft order",
         Basis.FACT: "Team", Basis.STYLE: "Playstyle", Basis.MET: "Met",
         Basis.WARFARE: "Warfare Rule", Basis.SKILLS: "Skills"}
CONFIDENCE = {Confidence.HIGH: "High confidence", Confidence.MEDIUM: "Medium confidence",
              Confidence.LOW: "Low confidence"}
LEAST_CARD = 138  # width below which a card says too little; then fewer are shown at once
MOST = 5
LOW_CARD = 60  # below this a card shows only the name and the points
USE_TOP = "Use top players' counted matches"
NOTHING_REVIEWED = "Nothing is reviewed yet, so nobody is suggested."


class View(Enum):
    WHY = ("Why", "question", "Why these heroes, one by one (Ctrl+1 to Ctrl+5)")
    ENEMY = ("Opponent", "swords", "What the opponent's team threatens, and what may come next")
    TEAM = ("My team", "shield", "What your team and your roster lack")
    BASIS = ("Basis", "info", "What the advice rests on, and what it does not know")


class Form(Enum):
    """How the panel is laid out. The draft screen chooses it by the shape of the window."""

    STRIP = "strip"  # a row of cards; the text opens in place of the hero list
    ROW = "row"  # a row of cards with the text below
    COLUMN = "column"  # cards one below the other, then the text
    BROAD = "broad"  # cards, text and opponent side by side


SURE = {Confidence.HIGH: "quite sure", Confidence.MEDIUM: "probably",
        Confidence.LOW: "only a guess"}


def guess_text(guess: StyleGuess) -> str:
    """How the opponent seems to want to win, and how sure that is."""
    return f"{guess.text.rstrip('.')}, {SURE[guess.confidence]}"


def _place_why(point: Point) -> str:
    return f"{'Skill' if point.sure else 'Habit'}: {point.text}"


def headings(kind: Kind, styles: tuple[str, ...], many: bool = False) -> tuple[str, ...]:
    """What the first suggestion is called, or `many` of them: with the names of the chosen
    playstyles, and in fewer words for where they find no room."""
    final = kind is Kind.FINAL_BAN
    words = {Kind.PICK: "Best pick", Kind.PRE_BAN: "Best pre-ban",
             Kind.FINAL_BAN: "Best ban" if many else "Ban this"}[kind] + "s" * many
    if not styles:
        return (words,)
    about = f"{words}: best for" if final and not many else f"{words} for"
    every = " and ".join(filter(None, (", ".join(styles[:-1]), styles[-1])))
    return (f"{about} {every}", f"{about} your style{'s' * (len(styles) > 1)}", words)


def points_text(suggestion: Suggestion) -> str:
    """What each kind of reason added and took away. Never added up without saying so."""
    return " · ".join(
        f"{SHORT[basis]} " + " ".join(
            f"{points:+d}".replace("-", "−") for points in (plus, minus) if points)
        for basis, plus, minus in suggestion.contributions)


def brief(reason: Reason) -> str:
    return reason.brief or reason.text


def footing_text(suggestion: Suggestion, sure: bool = True) -> str:
    """Confidence, sample size and age in a few words."""
    word = "Observed only" if suggestion.observed_only else CONFIDENCE.get(suggestion.confidence)
    sample = f"{suggestion.sample:,} matches" if suggestion.sample else ""
    day = f"as of {suggestion.day}" if suggestion.day else ""
    return " · ".join(filter(None, (word if sure else "", sample, day)))


def strength_text(suggestion: Suggestion) -> str:
    """How strong the evidence is, before what it adds up to: a card's line under the name."""
    points = points_text(suggestion)
    if suggestion.general:
        return f"General choice · {points}" if points else "General choice"
    if suggestion.observed_only:
        return points.replace("Observed", "Only observed", 1)
    return f"{CONFIDENCE[suggestion.confidence]} · {points}"


def _short(name: str) -> str:
    """"M. S. Iseria" for "Monarch of the Sword Iseria": the last word tells them apart."""
    words = name.split()
    first = [f"{word[0]}." for word in words[:-1] if word.lower() not in ("of", "the", "and")]
    return " ".join([*first, *words[-1:]])


@dataclass(frozen=True)
class Why:
    """The main reason in a few words, for a card with room for one line."""

    word: str  # "vs", "with" or "counters"; empty if the reason names no hero
    words: str  # the hero it is about, or else the reason itself
    more: int = 0  # further heroes of the same reason

    def fitted(self, metrics: QFontMetricsF, width: float) -> str:
        if not self.word:
            return self.words
        more = f" +{self.more}" if self.more else ""
        text = f"{self.word} {self.words}{more}"
        if metrics.horizontalAdvance(text) <= width:
            return text
        return f"{self.word} {_short(self.words)}{more}"


def why_of(suggestion: Suggestion, advice: Advice, name: Callable[[str], str]) -> Why:
    """"vs" an enemy hero or "with" one of the same team. A ban "counters" the player's hero."""
    reason = suggestion.reasons[0]
    if not reason.heroes:
        return Why("", brief(reason))
    enemy = reason.heroes[0] in {threat.hero for threat in advice.threats}
    if advice.target is not None and advice.target.kind is Kind.PICK:
        word = "vs" if enemy else "with"
    else:  # banned heroes work with their own team, and against the player's
        word = "with" if enemy else "counters"
    return Why(word, name(reason.heroes[0]), len(reason.heroes) - 1)


class AdviceCard(QAbstractButton):
    """One suggestion: the hero, the strongest reason, a weakness, and what it rests on."""

    def __init__(self, pictures: HeroPictures, number: int) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._pictures, self._number = pictures, number
        self._hero: Hero | None = None
        self.suggestion: Suggestion | None = None
        self.low = False  # only three lines: who, why and the risk
        self.name = ""
        self.why = Why("", "")
        self._hover, self._chosen = Blend(self), Blend(self, ms=NORMAL)
        self._come = Blend(self, ms=NORMAL, value=1)
        self.toggled.connect(self._chosen.to)

    def sizeHint(self) -> QSize:
        return QSize(170, 104)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, 46)

    def show_suggestion(self, suggestion: Suggestion, hero: Hero | None, name: str,
                        why: Why) -> None:
        if self.suggestion is None or self.suggestion.hero != suggestion.hero:
            self._come.restart()
        self.suggestion, self._hero, self.name, self.why = suggestion, hero, name, why
        said = (f"Suggestion {self._number}: {name}", points_text(suggestion),
                suggestion.reasons[0].text, f"Weakness: {suggestion.risks[0].text}",
                footing_text(suggestion))
        self.setAccessibleName(". ".join(part.rstrip(".") for part in said if part))
        self.setToolTip(f"<p style='width: 300px'><b>{escape(name)}</b><br>"
                        f"{escape(suggestion.reasons[0].text)}<br>Click to read why "
                        f"(Ctrl+{self._number}). Alt+{self._number} enters this hero.</p>")
        self.update()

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
        hover, chosen = self._hover.value, self._chosen.value
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS - 2)
        ground = QLinearGradient(box.topLeft(), box.bottomLeft())
        ground.setColorAt(0, mix(mix(colour("raised"), colour("hover"), hover),
                                 mix(colour("raised"), colour("accent"), 0.16), chosen))
        ground.setColorAt(1, colour("surface"))
        painter.fillPath(shape, ground)
        if self.suggestion is not None:
            painter.save()
            painter.setClipPath(shape)
            painter.setOpacity(0.3 + 0.7 * self._come.value)
            self._paint_words(painter, box)
            painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(mix(mix(colour("border"), colour("secondary"), hover),
                                colour("accent"), chosen), 1 + 0.6 * chosen))
        painter.drawPath(shape)
        if self.hasFocus():
            painter.setPen(QPen(colour("secondary"), 1.6))
            painter.drawPath(rounded(box.adjusted(2.5, 2.5, -2.5, -2.5), RADIUS - 4))

    def _paint_words(self, painter: QPainter, box: QRectF) -> None:
        suggestion, base = self.suggestion, self.font()
        name_font, plain, small = sized(base, 0.5, True), sized(base, -0.5), sized(base, -1)
        line, small_line = QFontMetricsF(plain).height(), QFontMetricsF(small).height()
        if self.low:
            self._paint_line(painter, box)
            return
        size = min(box.height() - 10, 40 if box.height() < 122 else 46)
        face = QRectF(box.left() + 7, box.top() + 5 if box.height() < 122 else box.top() + 8,
                      size, size)
        if self._hero is not None:
            self._pictures.icon(self._hero).paint(painter, face.toRect())
        beside = QRectF(face.right() + 8, face.top(), box.right() - face.right() - 14, 0)
        rows = len(lines_of(self.name, QFontMetricsF(name_font), beside.width(), 2))
        y = write(painter, beside, self.name, name_font, colour("text"), 2)
        spare = 3 - rows if box.height() > 90 or rows == 1 else 0
        if spare:
            beside.setTop(y)
            y = write(painter, beside, strength_text(suggestion), small, colour("accent"), spare)
        words = QRectF(box.left() + 9, max(y, face.bottom()) + 3, box.width() - 18, 0)
        # A reason and a weakness come first. What they rest on is added where there is room.
        lines = int((box.bottom() - words.top() - 4) // line)
        foot = (footing_text(suggestion, sure=False)
                if lines >= (4 if words.width() > 300 else 5) else "")
        lines -= bool(foot)
        weakness = max(1, min(3, lines // 2)) if lines > 1 else 0
        left = lines - weakness
        for place, reason in enumerate(suggestion.reasons[:3]):  # more of them on tall cards
            if left < 1 or place and reason.points <= 0:
                break
            text = suggestion.headline if suggestion.headline and not place else brief(reason)
            metrics = QFontMetricsF(plain)
            rows = len(lines_of(text, metrics, words.width(), left))
            words.setTop(write(painter, words, text, plain, colour("text"), left))
            left -= rows
        if weakness:
            icons.draw(painter, "report", QRectF(words.left(), words.top() + 1, line - 3, line - 3),
                       colour("accent"), 2)
            write(painter, words.adjusted(line + 2, 0, 0, 0), brief(suggestion.risks[0]), plain,
                  colour("muted"), weakness + left)
        if foot:
            write(painter, QRectF(words.left(), box.bottom() - small_line - 4, words.width(), 0),
                  foot, small, colour("muted"))


    def _paint_line(self, painter: QPainter, box: QRectF) -> None:
        """On a low card: who, and how sure; "vs" or "with" whom; and the main risk."""
        suggestion, base = self.suggestion, self.font()
        bold, plain, small = sized(base, -0.5, True), sized(base, -0.5), sized(base, -1)
        line = QFontMetricsF(plain).height()
        top = box.top() + max(2.0, (box.height() - 3 * line) / 2)
        face = QRectF(box.left() + 6, top, line, line)
        if self._hero is not None:
            self._pictures.icon(self._hero).paint(painter, face.toRect())
        sure = "Observed" if suggestion.observed_only else CONFIDENCE[
            suggestion.confidence].split()[0]
        wide = QFontMetricsF(small).horizontalAdvance(sure) + 2
        right = box.right() - 6
        write(painter, QRectF(right - wide, top, wide, line), sure, small, colour("accent"))
        write(painter, QRectF(face.right() + 5, top, right - wide - face.right() - 9, line),
              self.name, bold, colour("text"))
        words = QRectF(box.left() + 6, top + line, right - box.left() - 6, line)
        write(painter, words, self.why.fitted(QFontMetricsF(plain), words.width()), plain,
              colour("text"))
        words.translate(0, line)
        icons.draw(painter, "report", QRectF(words.left(), words.top() + 1, line - 4, line - 4),
                   colour("accent"), 2)
        write(painter, words.adjusted(line, 0, 0, 0), brief(suggestion.risks[0]), small,
              colour("muted"))


class Reader(QTextBrowser):
    """Text with small faces, made from advice. Nothing in it opens a web page."""

    def __init__(self, name: str) -> None:
        super().__init__(objectName="heroText")
        self.setOpenLinks(False)
        self.setAccessibleName(name)
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 60)


class AdvicePanel(QFrame):
    """Cards on top or at the side, and one text that answers the question chosen above it."""

    wanted = Signal(str)  # enter this hero
    answered = Signal(str, bool)  # a hero, and whether the suggestion was helpful
    go = Signal(object)  # a Go: the player wants to do something about a note
    group_chosen = Signal(object)  # whose statistics: None follows the league
    opened = Signal(bool)  # in a strip: the text needs the room of the hero list
    folded = Signal(bool)

    def __init__(self, pictures: HeroPictures, hero: Callable[[str], Hero | None],
                 name: Callable[[str], str], parent=None) -> None:
        super().__init__(parent, objectName="advice")
        self._pictures, self._hero, self._name = pictures, hero, name
        self.advice: Advice | None = None
        self.why_entered = ""  # why the hero was taken or banned who is being corrected
        self.view: View | None = None  # None: closed, in a strip only
        self.form = Form.STRIP
        self.is_folded = False
        self._chosen: str | None = None  # the suggestion that is explained
        self._about: tuple[Suggestion, str] | None = None  # any other hero that was marked
        self._feedback: Mapping[str, bool] = {}
        self._since = QElapsedTimer()  # when a hero was last entered from here
        self._turned = False  # the review was opened by itself at the end of the draft
        self._came = False  # so was the plan for the fight, in place of the line-ups
        self._count = ""  # after the title: how many of the suggestions there is room for
        self._planned = False  # whether there is a plan for the fight
        self._mapped = False  # whether there is room to show the places as a map
        self._card_height, self._stacked = 104, False

        self.title = FadeLabel(12)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.buttons: dict[View, Button] = {}
        self._head = QHBoxLayout()
        self._head.setSpacing(6)
        self._head.addWidget(self.title, 1)
        for view in View:
            word, emblem, tip = view.value
            button = Button(icon(emblem), word, checkable=True, toolTip=tip)
            button.setAccessibleName(word)
            button.clicked.connect(lambda _=False, v=view: self._press(v))
            self.buttons[view] = button
        self.fold_button = Button(icon("close"), "", objectName="tool")
        self.fold_button.clicked.connect(lambda: self.fold(not self.is_folded))
        for button in (*self.buttons.values(), self.fold_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # typing stays with the search field
            button.setMinimumWidth(34)
            self._head.addWidget(button)

        self.message = QLabel(objectName="muted")
        self.message.setTextFormat(Qt.TextFormat.RichText)
        self.message.setWordWrap(True)
        self.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.message.linkActivated.connect(self._follow)
        # The one thing that brings suggestions while nothing is reviewed. It stays the
        # player's choice: the figures are of other players than their league.
        self.top_button = Button(USE_TOP, objectName="primary")
        self.top_button.setAccessibleName(USE_TOP)
        self.top_button.setMinimumWidth(34)
        self.top_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.top_button.clicked.connect(lambda _=False: self.go.emit(Go.TOP_PLAYERS))
        said = QHBoxLayout()
        said.setSpacing(8)
        said.addWidget(self.message, 1)
        said.addWidget(self.top_button, 0, Qt.AlignmentFlag.AlignTop)
        self.cards = [AdviceCard(pictures, number) for number in range(1, MOST + 1)]
        self._cards = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._cards.setSpacing(6)
        for card in self.cards:
            card.clicked.connect(lambda _=False, c=card: self._press_card(c))
            self._cards.addWidget(card)
        self._cards_box = QWidget()
        self._cards_box.setLayout(self._cards)
        self._cards.setContentsMargins(0, 0, 0, 0)

        self.reader = Reader("Advice in words")
        self.reader.anchorClicked.connect(lambda url: self._follow(url.toString()))
        self.second = Reader("The opponent and your team")
        self.second.anchorClicked.connect(lambda url: self._follow(url.toString()))
        self.take_button = Button(icon("done"), "Enter this hero", objectName="primary")
        self.take_button.clicked.connect(self._take)
        self.helpful = {
            True: Button(icon("done"), "Helpful", checkable=True),
            False: Button(icon("close"), "Not helpful", checkable=True)}
        for value, button in self.helpful.items():
            button.setToolTip("Kept with this draft on this PC. Nothing learns from it yet.")
            button.clicked.connect(lambda _=False, v=value: self._answer(v))
        self.group = QComboBox()
        self.group.setAccessibleName("Whose statistics")
        self.group.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.group.setMinimumContentsLength(8)
        self.group.activated.connect(lambda _: self.group_chosen.emit(self.group.currentData()))
        self._foot = QWidget()
        foot = QHBoxLayout(self._foot)
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(6)
        for button in (self.take_button, *self.helpful.values()):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.setMinimumWidth(34)
            button.setAccessibleName(button.text())
            foot.addWidget(button)
        self._group_word = QLabel("Statistics of", objectName="muted")
        self._group_word.setMinimumWidth(0)
        foot.addWidget(self._group_word)
        foot.addWidget(self.group)
        foot.addStretch()
        self._words = {button: button.text() for button in (
            *self.buttons.values(), self.take_button, *self.helpful.values())}

        self._text = QWidget()
        text = QVBoxLayout(self._text)
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(6)
        text.addWidget(self.reader, 1)
        text.addWidget(self._foot)
        self._body = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._body.setSpacing(8)
        self._body.addWidget(self._cards_box)
        self._body.addWidget(self._text, 1)
        self._body.addWidget(self.second, 1)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._layout.addLayout(self._head)
        self._layout.addLayout(said)
        self._layout.addLayout(self._body, 1)
        self._place()

    # Shape

    def set_form(self, form: Form, card_height: int, stacked: bool = False) -> None:
        """`stacked`: a strip whose cards stand one below the other, in a narrow high window."""
        if (form, card_height, stacked) == (self.form, self._card_height, self._stacked):
            return
        moved = form is not self.form
        self.form, self._card_height, self._stacked = form, card_height, stacked
        if moved:
            if form is Form.STRIP:
                self.view = None
            elif self.view is None or form is Form.BROAD:
                self._turned = (self.advice is not None and self.advice.target is None
                                and not self._planned)
                self.view = View.TEAM if self._turned else View.WHY
        self._place()

    @property
    def _low(self) -> bool:
        return self._stacked or self._card_height < LOW_CARD

    @property
    def is_open(self) -> bool:
        """In a strip: whether the text is shown in place of the hero list."""
        return self.form is Form.STRIP and self.view is not None and not self.is_folded

    def _place(self) -> None:
        strip, broad = self.form is Form.STRIP, self.form is Form.BROAD
        column = self.form in (Form.COLUMN, Form.BROAD)
        framed = column or self.form is Form.ROW
        self.setObjectName("panel" if framed else "advice")
        self.style().unpolish(self)
        self.style().polish(self)
        edge = (14, 10, 14, 10) if framed else (0, 4, 0, 0)
        self._layout.setContentsMargins(*edge)
        self._cards.setDirection(QBoxLayout.Direction.TopToBottom if column or self._stacked
                                 else QBoxLayout.Direction.LeftToRight)
        self._body.setDirection(QBoxLayout.Direction.LeftToRight if broad
                                else QBoxLayout.Direction.TopToBottom)
        self._body.setSpacing(GAP if broad else 8)
        for place, share in ((0, 4 if broad else 0), (1, 5 if broad else 1), (2, 4)):
            self._body.setStretch(place, share)
        for card in self.cards:
            card.setFixedHeight(self._card_height)
            card.low = self._low
            card.update()
        self._cards_box.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Preferred if broad else QSizePolicy.Policy.Maximum)
        self._body.setAlignment(
            self._cards_box, Qt.AlignmentFlag.AlignTop if broad else Qt.AlignmentFlag(0))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum if (
            strip and self.view is None or self.is_folded) else QSizePolicy.Policy.Expanding)
        self._show()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._planned and self._mapped != self._has_room():
            self._show()
        self._fit()

    def _has_room(self) -> bool:
        share = 0.38 if self.form is Form.BROAD else 1
        return share * self.width() >= 44 * QFontMetricsF(self.font()).averageCharWidth()

    def _fit(self) -> None:
        """As many cards as can be read, and words on buttons where there is room."""
        margins = self._layout.contentsMargins()
        width = self.width() - margins.left() - margins.right()
        count = len(self.advice.suggestions) if self.advice else 0
        if self.form in (Form.STRIP, Form.ROW) and not self._stacked:
            count = min(count, max(2, (width + 6) // (LEAST_CARD + 6)))
        for place, card in enumerate(self.cards):
            card.setVisible(place < count)
        if self.advice:
            every = len(self.advice.suggestions)
            self._count = (f" · {count}/{every}" if 0 < count < every and not self.is_folded
                           else "")
            self.title.setText(self._titles()[0] + self._count)
        metrics = QFontMetricsF(self.font())
        self.top_button.setText(USE_TOP if metrics.horizontalAdvance(USE_TOP) + 40 <= width * 0.6
                                else "Use top players")

        def fits(buttons, room: float) -> bool:
            return sum(metrics.horizontalAdvance(self._words[b]) + 58 for b in buttons) <= room
        # In a narrow window the title is read whole, and the buttons make do with icons.
        kept = 190
        if width < 420:
            kept = max(kept, QFontMetricsF(self.title.font()).horizontalAdvance(
                self.title.text()) + 60)
        for group, room in ((tuple(self.buttons.values()), width - kept),
                            ((self.take_button, *self.helpful.values()), self._text.width())):
            words = fits(group, room)
            for button in group:
                button.setText(self._words[button] if words else "")
        self._group_word.setVisible(self.view is View.BASIS and width > 330)
        if self.advice and len(self._titles()) > 1:
            self._shorten_title(width)
        self._place_title(width)

    def _titles(self) -> tuple[str, ...]:
        """What the suggestions are, from the most words to the fewest."""
        advice = self.advice
        if self._planned and self.view is View.WHY:
            return ("Plan for the fight",)
        styles = advice.plan.styles if advice.plan else ()
        if not advice.suggestions or advice.ahead or not styles:
            return (advice.title,)
        return headings(advice.target.kind, styles, many=True)

    def _shorten_title(self, width: int) -> None:
        room = width - sum(button.sizeHint().width() + 6
                           for button in (*self.buttons.values(), self.fold_button)
                           if not button.isHidden())
        metrics = QFontMetricsF(self.title.font())
        titles = [title + self._count for title in self._titles()]
        self.title.setText(next((title for title in titles if metrics.horizontalAdvance(title)
                                 <= (width if width < 420 else room - 6)), titles[-1]))

    def _place_title(self, width: int) -> None:
        """On a line of its own where the buttons leave too little of it to read."""
        needed = QFontMetricsF(self.title.font()).horizontalAdvance(self.title.text()) + 6
        needed += sum(button.sizeHint().width() + 6
                      for button in (*self.buttons.values(), self.fold_button)
                      if not button.isHidden())
        alone = width < 420 and needed > width
        if alone == (self._head.indexOf(self.title) < 0):
            return
        if alone:
            self._head.removeWidget(self.title)
            self._head.insertStretch(0, 1)
            self._layout.insertWidget(0, self.title)
        else:
            self._layout.removeWidget(self.title)
            self._head.takeAt(0)
            self._head.insertWidget(0, self.title, 1)

    # What is shown

    def show_advice(self, advice: Advice, feedback: Mapping[str, bool]) -> None:
        kept = self.advice is not None and advice.target == self.advice.target
        self.advice, self._feedback, self._about = advice, feedback, None
        suggested = [suggestion.hero for suggestion in advice.suggestions]
        if not kept or self._chosen not in suggested:
            self._chosen = suggested[0] if suggested else None
        for card, suggestion in zip(self.cards, advice.suggestions, strict=False):
            card.show_suggestion(suggestion, self._hero(suggestion.hero),
                                 self._name(suggestion.hero),
                                 why_of(suggestion, advice, self._name))
        finished = advice.target is None
        planned = finished and says_something(advice.fight)
        if planned and not self._planned:  # the plan comes first; the review waits behind it
            self._came, self._turned = self.view is None, False
            self.view = View.WHY
            self._place()
        elif not finished and self._came:
            self.view, self._came = None, False
            self._place()
        self._planned = planned
        if finished and not planned and self.view is View.WHY:
            self.view, self._turned = View.TEAM, True
        elif not finished and self._turned:
            self.view, self._turned = View.WHY if self.view else None, False
        self.title.setToolTip(f"{advice.title}. Ctrl+1 to Ctrl+5 explain the suggestions, also "
                              "those there is no room for. Alt+1 to Alt+5 enter them.")
        self._show()

    def show_feedback(self, feedback: Mapping[str, bool]) -> None:
        self._feedback = feedback
        self._show()

    def show_about(self, about: tuple[Suggestion, str] | None) -> None:
        """Why a hero the player marked in the list does or does not suit."""
        if about is not None and self.advice is not None and any(
                suggestion.hero == about[0].hero for suggestion in self.advice.suggestions):
            self._chosen, about = about[0].hero, None  # it is one of the suggestions
            self._about = about
            self._show()
        elif about != self._about:
            self._about = about
            self._show()

    def ask_about(self, hero: str, about: tuple[Suggestion, str] | None) -> None:
        """Open the answer to "why (not) this hero?". `about` is None for a suggestion."""
        if about is None:
            self._chosen = hero
        self._about = about
        if self.is_folded or self.view is not View.WHY:
            self._press(View.WHY)
        self._show()

    def fill_groups(self, entries: list[tuple[str, object]], chosen: object) -> None:
        self.group.clear()
        for text, value in entries:
            self.group.addItem(text, value)
        self.group.setCurrentIndex(max(0, self.group.findData(chosen)))

    def choose(self, number: int) -> None:
        """Explain this suggestion; the same one again closes the text."""
        if self.advice and number < len(self.advice.suggestions):
            self._press_card(self.cards[number])

    def close_text(self) -> None:
        if self.is_open:
            self.view = None
            self._place()
            self.opened.emit(False)

    def fold(self, folded: bool) -> None:
        was_open = self.is_open
        self.is_folded = folded
        self._place()
        if was_open != self.is_open:
            self.opened.emit(self.is_open)
        self.folded.emit(folded)

    def _press(self, view: View) -> None:
        was_open, self._turned = self.is_open, False
        if self.is_folded:
            self.is_folded = False
            self.view = view
            self.folded.emit(False)
        else:
            self.view = None if self.form is Form.STRIP and self.view is view else view
        self._place()
        if self.is_open != was_open:
            self.opened.emit(self.is_open)

    def _press_card(self, card: AdviceCard) -> None:
        again = (self.view is View.WHY and self._about is None
                 and card.suggestion.hero == self._chosen)
        self._chosen, self._about = card.suggestion.hero, None
        if self.form is Form.STRIP and again:
            self.close_text()
        elif self.view is View.WHY:
            self._show()
        else:
            self._press(View.WHY)
        self._show()

    def _explained(self) -> Suggestion | None:
        if self._about is not None:
            return self._about[0]
        return next((s for s in self.advice.suggestions if s.hero == self._chosen), None)

    def _show(self) -> None:
        advice, folded = self.advice, self.is_folded
        self.fold_button.setIcon(icon("add" if folded else "close"))
        tip = "Show the advice" if folded else "Fold the advice away"
        self.fold_button.setToolTip(tip)
        self.fold_button.setAccessibleName(tip)
        for view, button in self.buttons.items():
            button.setChecked(view is self.view and not folded)
        if advice is None:
            for part in (self.message, self._cards_box, self._text, self.second):
                part.hide()
            return
        finished = advice.target is None
        why = self.buttons[View.WHY]
        self._words[why] = "Fight" if self._planned else View.WHY.value[0]
        why.setIcon(icon("target" if self._planned else View.WHY.value[1]))
        why.setAccessibleName("Plan for the fight" if self._planned else View.WHY.value[0])
        why.setToolTip("Where to place your heroes, and how to play it" if self._planned
                       else View.WHY.value[2])
        team = self.buttons[View.TEAM]
        self._words[team] = "Review" if finished else View.TEAM.value[0]
        team.setAccessibleName(self._words[team])
        team.setToolTip("What fitted and what stayed open" if finished else View.TEAM.value[2])
        said = self._message()
        self.message.setText(said)
        self.message.setVisible(bool(said) and not folded and not (
            self.is_open and self._low))
        waiting = advice.nothing is not None and advice.nothing.go is Go.TOP_PLAYERS
        self.top_button.setVisible(waiting and not self.message.isHidden())
        self.top_button.setToolTip(advice.nothing.text if waiting else "")
        # In a low window the open text needs the height; it links to every suggestion itself.
        crowded = self.is_open and self._low
        self._cards_box.setVisible(bool(advice.suggestions) and not folded and not crowded)
        text = self.view is not None and not folded
        self._text.setVisible(text)
        self.second.setVisible(self.form is Form.BROAD and not folded)
        explained = self._explained()
        for card in self.cards:
            card.setChecked(self.view is View.WHY and explained is not None
                            and card.suggestion is explained)
        if text:
            self._fill_text(explained)
        if self.form is Form.BROAD and not folded:
            self._write(self.second, self._enemy() + (
                "" if self.view is View.TEAM else self._team()))
        self._fit()

    def _message(self) -> str:
        """What to say above the cards, or where there are none."""
        advice = self.advice
        notes = [note for note in (advice.nothing, advice.caution, advice.rests) if note]
        if advice.nothing is not None and advice.nothing.go is Go.TOP_PLAYERS:
            return escape(NOTHING_REVIEWED)  # the button beside it says what can be done
        if notes and self._card_height < LOW_CARD:  # one line; the open text has all of it
            first, _, more = notes[0].text.partition(". ")
            return escape(first.rstrip(".")) + ". " + (
                f"<a style='color: {COLOURS['accent']}' href='open:'>More</a>"
                if more or notes[1:] or notes[0].go else "")
        if notes:
            return " ".join(map(self._note, notes))
        if advice.review:
            if self._planned and self.view is View.WHY:
                return ""  # the plan is open, and nothing else is asked now
            good = sum(line.good is True for line in advice.review)
            bad = sum(line.good is False for line in advice.review)
            return escape(f"{good} {'thing' if good == 1 else 'things'} fitted, {bad} worked "
                          "against you. Open Review to read which.")
        if not advice.suggestions and advice.target is not None:
            if advice.target.place is not None:
                why = self.why_entered.rstrip(".")
                return (f"<b>{escape(why)}.</b> " if why else "") + (
                    "Suggestions come back after the correction.")
            if advice.likely:
                return escape("Likely: " + ", ".join(
                    self._name(likely.hero) for likely in advice.likely[:4]) + ".")
            return "Nothing points to what the opponent will do."
        return ""

    def _fill_text(self, explained: Suggestion | None) -> None:
        advice, view = self.advice, self.view
        why = view is View.WHY and explained is not None
        suggested = why and explained in advice.suggestions
        self.take_button.setVisible(suggested and not advice.ahead)
        for value, button in self.helpful.items():
            button.setVisible(suggested)
            button.setChecked(suggested and self._feedback.get(explained.hero) is value)
        self.group.setVisible(view is View.BASIS and self.group.count() > 0)
        self._foot.setVisible(suggested or view is View.BASIS and self.group.count() > 0)
        content = {View.WHY: self._why, View.ENEMY: self._enemy, View.TEAM: self._team,
                   View.BASIS: self._basis}[view]
        self._write(self.reader, content())

    def _write(self, reader: Reader, content: str) -> None:
        document = reader.document()
        for hero_id in self._faces:
            hero = self._hero(hero_id)
            if hero is not None:
                document.addResource(QTextDocument.ResourceType.ImageResource,
                                     QUrl(f"face:{hero_id}"),
                                     self._pictures.icon(hero).pixmap(QSize(64, 64)))
        self._faces = {}
        reader.setHtml(f"<div style='line-height: 118%'>{content}</div>")

    _faces: dict[str, None] = {}

    # The texts

    def _face(self, hero: str, size: int = 30) -> str:
        if self._hero(hero) is None:
            return ""
        self._faces = {**self._faces, hero: None}
        return f"<img src='face:{escape(hero)}' width='{size}' height='{size}'>&nbsp;"

    def _title(self, hero: str, more: str = "") -> str:
        return (f"<p style='margin: 10px 0 2px 0'>{self._face(hero)}"
                f"<span style='font-size: large; font-weight: 700'>{escape(self._name(hero))}"
                f"</span> {more}</p>")

    @staticmethod
    def _caption(text: str) -> str:
        return (f"<p style='margin: 12px 0 2px 0; color: {COLOURS['accent']}; "
                f"font-weight: 700'>{escape(text)}</p>")

    @staticmethod
    def _quiet(text: str) -> str:
        return f"<span style='color: {COLOURS['muted']}'>{escape(text)}</span>"

    def _line(self, content: str, colour_name: str = "text") -> str:
        return (f"<p style='margin: 3px 0 3px 10px; color: {COLOURS[colour_name]}'>"
                f"{content}</p>")

    def _note(self, note: Note) -> str:
        words = {Go.REVIEW: "Open the review", Go.ROSTER: "Open Roster",
                 Go.STATISTICS: "Open Statistics", Go.TOP_PLAYERS: "Use them now",
                 Go.DATA: "Get hero data"}
        link = (f" <a style='color: {COLOURS['accent']}' href='go:{note.go.value}'>"
                f"{words[note.go]}</a>" if note.go else "")
        return escape(note.text) + link

    def _reason(self, reason: Reason, limits: bool = True) -> str:
        """A reason with its kind, its weight, what it rests on, and how it works."""
        sign = f"{reason.points:+d}".replace("-", "−") if reason.points else "0"
        facts = [reason.basis.value.capitalize(), f"counts {sign}"]
        if reason.confidence:
            facts.append(CONFIDENCE[reason.confidence].lower())
        if reason.source:
            facts.append(reason.source)
        if reason.basis is Basis.OBSERVED:
            facts.append(f"{reason.sample:,} matches" if reason.sample
                         else "number of battles unknown")
        if reason.day:
            facts.append(f"{'until' if reason.basis is Basis.OBSERVED else 'reviewed'} "
                         f"{reason.day}")
        text = f"<b>{escape(reason.text)}</b><br>{self._quiet(' · '.join(facts))}"
        if reason.why:
            text += f"<br>{escape(reason.why)}"
        if limits and reason.watch:
            text += f"<br>{self._quiet('Watch for: ' + ' '.join(reason.watch))}"
        if reason.check_again:
            text += (f"<br><span style='color: {COLOURS['accent']}'>To check again: the game "
                     "changed after this was reviewed.</span>")
        return self._line(text)

    def _why(self) -> str:
        advice, shown = self.advice, self._explained()
        parts = []
        if self._planned and self._about is None:
            return self._fight()
        if shown is None:
            if advice.nothing:
                parts.append(self._line(self._note(advice.nothing)))
            parts.append(self._proposals())
            if advice.target is not None and not advice.nothing:
                parts.append(self._enemy())
            return "".join(parts) or self._line("The draft is finished. See the review.")
        links = []
        for number, suggestion in enumerate(advice.suggestions, 1):
            name = f"{number} {escape(self._name(suggestion.hero))}"
            links.append(f"<b>{name}</b>" if suggestion is shown else
                         f"<a style='color: {COLOURS['opponent']}' href='why:{number}'>{name}</a>")
        parts.append(f"<p style='margin: 0'>{' &nbsp; '.join(links)}</p>")
        contributions = points_text(shown)
        parts += [self._line(self._note(note), "accent") for note in (
            advice.caution, advice.rests) if note and self._about is None]
        parts.append(self._title(shown.hero, self._quiet(contributions)))
        if self._about is not None and self._about[1]:
            parts.append(self._line(
                f"<b>Why it is not suggested:</b> {escape(self._about[1])}", "accent"))
        parts.append(self._line(self._quiet(footing_text(shown))))
        if advice.ahead and self._about is None:
            parts.append(self._line(self._quiet(
                "Looking ahead: it can only be entered on your turn, if it is still free.")))
        parts.append(self._caption("For it"))
        parts += [self._reason(reason) for reason in shown.reasons] or [
            self._line(self._quiet("Nothing on record."))]
        parts.append(self._caption("Weaknesses and risks"))
        parts += [self._reason(risk, limits=False) for risk in shown.risks]
        if shown.unknown:
            parts.append(self._caption("Not known"))
            parts += [self._line(self._quiet(line)) for line in shown.unknown]
        if shown.alternatives:
            parts.append(self._caption("Alternatives"))
            parts.append(self._line(" &nbsp; ".join(
                f"{self._face(hero, 24)}{escape(self._name(hero))}"
                for hero in shown.alternatives)))
        if shown.not_reviewed:
            parts.append(self._caption("Not reviewed, and not counted"))
            parts += [self._line(self._quiet(claim)) for claim in shown.not_reviewed]
        elif self._about is None:
            parts.append(self._proposals())
        return "".join(parts)

    def _fight(self) -> str:
        """The same plan as in Live mode, in words: the four places as a small map, then how
        to play it."""
        plan, parts = self.advice.fight, []
        self._mapped = self._has_room()
        if plan.places and not self._mapped:
            parts.append(self._caption(PLACES))
            parts += [self._line(
                f"{self._face(point.hero, 24)}<span style='color: {COLOURS['accent']}; "
                f"font-weight: 700'>{SPOT_WORDS[spot]}:</span> {escape(self._name(point.hero))}"
                + (f"<br>{self._quiet(_place_why(point))}" if point.text else ""))
                for spot, point in plan.places]
        elif plan.places:
            at = {spot: point for spot, point in plan.places}

            def place(spot: Spot) -> str:
                point = at.get(spot)
                if point is None:
                    return "<td></td>"
                said = _place_why(point) if point.text else ""
                where = SPOT_WORDS[spot] + (
                    f", <span style='color: {COLOURS['opponent']}'>facing the enemy&nbsp;›</span>"
                    if spot is Spot.FRONT else "")
                return (f"<td width='33%' align='center'>{self._face(point.hero, 44)}<br>"
                        f"<b>{escape(self._name(point.hero))}</b><br>"
                        f"<span style='color: {COLOURS['accent']}'>{where}</span>"
                        + (f"<br>{self._quiet(said)}" if said else "") + "</td>")

            parts.append(self._caption(PLACES))
            parts.append(
                "<table width='100%' cellpadding='3'>"
                f"<tr><td></td>{place(Spot.TOP)}<td></td></tr>"
                f"<tr>{place(Spot.BACK)}<td></td>{place(Spot.FRONT)}</tr>"
                f"<tr><td></td>{place(Spot.BOTTOM)}<td></td></tr></table>")
        lines = lines_of_plan(plan)
        if lines:
            parts.append(self._caption(LINES))
        for line in lines:
            tone = "danger" if line.tone == "danger" else "accent"
            why = f"<br>{self._quiet(line.why)}" if line.why else ""
            parts.append(self._line(
                f"{self._face(line.hero, 24) if line.hero else ''}<span style='color: "
                f"{COLOURS[tone]}; font-weight: 700'>{line.caption}:</span> "
                f"{escape(line.text)}{why}"))
        return "".join(parts)

    def _proposals(self) -> str:
        if not self.advice.not_reviewed:
            return ""
        return self._caption("Not reviewed, and not counted") + "".join(
            self._line(self._quiet(claim)) for claim in self.advice.not_reviewed)

    def _enemy(self) -> str:
        advice, parts = self.advice, []
        if guess := advice.their_style:
            parts.append(self._caption(guess_text(guess)))
            parts += [self._line(
                (f"{self._face(point.hero, 24)}<b>{escape(self._name(point.hero))}</b>: "
                 if point.hero else "") + escape(point.text)
                + (f"<br>{self._quiet(point.why)}" if point.why else "")) for point in guess.why]
        if advice.threats:
            parts.append(self._caption("The opponent's heroes"))
        parts += [self._threat(threat) for threat in advice.threats]
        if advice.likely:
            parts.append(self._caption("What may come next"))
            parts += [self._likely(likely) for likely in advice.likely]
        return "".join(parts) or self._line(self._quiet(
            "The opponent has no hero yet, and nothing points to what comes next."))

    def _threat(self, threat: Threat) -> str:
        parts = [self._title(threat.hero)]
        parts += [self._line(escape(reason.text) + "<br>" + self._quiet(
            f"{reason.basis.value.capitalize()}" + (f". {reason.why}" if reason.why else "")))
            for reason in threat.against_you]
        for answer in threat.answers[:3]:
            state = "in your team" if answer.picked else "ready and still free"
            who = ", ".join(self._face(hero, 24) + escape(self._name(hero))
                            for hero in answer.heroes)
            parts.append(self._line(f"Answer, {state}: {who}<br>"
                                    f"{self._quiet(answer.reason.why)}"))
        if threat.known and not threat.answers:
            parts.append(self._line(self._quiet(
                "No reviewed answer is within reach." if threat.out_of_reach
                else "No answer is reviewed yet.")))
        parts += [self._line(self._quiet(line)) for line in threat.watch]
        return "".join(parts)

    def _likely(self, likely: Likely) -> str:
        mine = self._quiet("You have it ready.") if likely.ready else ""
        return self._title(likely.hero, mine) + "".join(
            self._line(f"{escape(reason.text)}<br>"
                       f"{self._quiet(reason.basis.value.capitalize())}")
            for reason in likely.reasons[:2])

    def _team(self) -> str:
        advice, parts = self.advice, []
        if advice.review:
            parts.append(self._caption("How the draft went"))
            for line in advice.review:
                word, ink = {True: ("Good", "accent"), False: ("Against you", "danger"),
                             None: ("Open", "muted")}[line.good]
                parts.append(self._line(
                    f"<span style='color: {COLOURS[ink]}'>{word}:</span> "
                    f"<b>{escape(line.title)}</b><br>{escape(line.text)}"))
        if plan := advice.plan:
            lines = [f"Still missing: {', '.join(plan.needs)}." if plan.needs else "",
                     f"Third pick: {self._name(plan.third)}. {plan.third_why}" if plan.third else "",
                     f"You cannot ban {', '.join(map(self._name, plan.fixed))}: Ban Protection."
                     if plan.fixed else ""]
            if any(lines):
                parts.append(self._caption("Your plan"))
                parts += [self._line(escape(line)) for line in lines if line]
        for gap in advice.gaps:
            parts.append(self._caption(f"Your team lacks {gap.name}"))
            who = " &nbsp; ".join(f"{self._face(hero, 24)}{escape(self._name(hero))}"
                                  for hero in gap.heroes[:6])
            more = f" and {len(gap.heroes) - 6} more" if len(gap.heroes) > 6 else ""
            parts.append(self._line(
                f"{who}{more}<br>" + self._quiet(
                    "Ready heroes whose skills or stats fit. Facts about them, no suggestions.")
                if gap.heroes else self._quiet("None of your free heroes is known to bring it.")))
        if advice.roster:
            parts.append(self._caption("Your roster"))
            parts += [self._line(escape(line)) for line in advice.roster]
        return "".join(parts) or self._line(self._quiet(
            "No gap is known, in your team or among your ready heroes."))

    def _basis(self) -> str:
        table = ("A reviewed entry adds 6, 4 or 1 by its confidence, or takes them away; 1 if it "
                 "is uncertain or clearly loses all the same. A clear result of counted matches "
                 "adds or takes 2, 4 or 6 by its size beyond chance, not by the number of "
                 "matches; 8 at most each way.")
        team = ("Every hero is judged by the best five your ready heroes still allow with it. What "
                "that five would lack (damage, somebody in front, help for allies) takes points "
                "away, and so does what one ban could take. Your playstyle decides between heroes "
                "who are near each other. If nothing is on record for this draft, overall results "
                "decide, and the hero is called a general choice.")
        bans = ("A pre-ban also counts how often a hero is picked or pre-banned (up to 4, or minus "
                "4 if hardly ever), how many of your ready heroes do clearly worse against it, "
                "whether you have an answer, and whether you could use the hero yourself.")
        ties = ("At equal points the larger effect comes first, then fully ready before Built. How "
                "often a hero is picked decides only when all of that is equal.")
        return "".join([self._caption("What the advice rests on"),
                        *(self._line(self._note(note)) for note in self.advice.notes),
                        self._caption("Points"),
                        *(self._line(self._quiet(text)) for text in (table, team, bans, ties))])

    # What the player does

    def shows(self, number: int) -> bool:
        """Whether the player can see which hero has this number: its card, or the open text,
        which names all of them."""
        if self.is_folded:
            return False
        return self.cards[number].isVisibleTo(self) or (
            self.view is View.WHY and self._about is None and self._text.isVisibleTo(self))

    def explained(self) -> str | None:
        """The suggestion the open text is about, if the player can enter it now."""
        shown = self._explained() if self.advice and self.view is View.WHY else None
        if shown is None or self.advice.ahead or shown not in self.advice.suggestions:
            return None
        return shown.hero

    def step(self, way: int) -> None:
        """Explain the next suggestion, or the one before."""
        heroes = [suggestion.hero for suggestion in self.advice.suggestions]
        if self.view is View.WHY and self._chosen in heroes:
            self._about = None
            self._chosen = heroes[(heroes.index(self._chosen) + way) % len(heroes)]
            self._show()

    def _take(self) -> None:
        """Beside the list the button stays, with the next hero on it. The second half of a
        double click must not enter that one too."""
        shown = self._explained()
        wait = QApplication.doubleClickInterval()
        if shown is None or self._since.isValid() and self._since.elapsed() < wait:
            return
        self._since.start()
        self.wanted.emit(shown.hero)

    def _answer(self, helpful: bool) -> None:
        shown = self._explained()
        if shown is not None:
            self.answered.emit(shown.hero, helpful)

    def _follow(self, link: str) -> None:
        kind, _, value = link.partition(":")
        if kind == "go":
            self.go.emit(Go(value))
        elif kind == "open":
            self._press(View.WHY)
        elif kind == "why" and value.isdigit():
            self._chosen = self.advice.suggestions[int(value) - 1].hero
            self._about = None
            self._show()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.form is Form.STRIP:  # a thin line towards the hero list, no frame of its own
            painter = QPainter(self)
            ink = QLinearGradient(QPointF(0, 0), QPointF(self.width(), 0))
            for place, alpha in ((0, 0), (0.5, 150), (1, 0)):
                ink.setColorAt(place, colour("accent", alpha))
            painter.fillRect(QRectF(0, 0, self.width(), 1), ink)
