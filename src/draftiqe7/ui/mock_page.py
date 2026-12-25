"""Mock Battle: the Battle Rules of the room, and how the match stands between its rounds.

The page asks what is set in the game's room, starts each round, and shows who is gone in the
next one. The rounds themselves are drafted on the Draft page, except in Draft Mode, whose
heroes come from the game (ui/draft_mode.py). The drafts are the only record of the match:
see db/mock_battles.py.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.db.mock_battles import (
    MOST_SAVED,
    Options,
    Standing,
    load_options,
    new_match,
    save_options,
    standing,
)
from draftiqe7.db.repositories import AppSettings
from draftiqe7.draft.mock_battle import (
    LINES,
    MAX_NAME,
    NAMES,
    BattleRules,
    Option,
    Room,
    Round,
    options,
)
from draftiqe7.draft.rules import current_rules, load_rules
from draftiqe7.draft.state import Draft, Side
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.ui import icons
from draftiqe7.ui.controls import Button, Card, FadeLabel, colour
from draftiqe7.ui.draft_mode import DraftModeView
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import Tag, row_of, wrapped
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import GAP, LARGE_TEXT, OWN_DENSITY, is_large
from draftiqe7.ui.welcome import scrolled

log = logging.getLogger("draftiqe7")

CHECK = "Check in the room"
_WIDEST = 1180  # of the column in the middle
_SIDE_BY_SIDE = 860  # from this width on the Battle Rules and their options stand side by side
_HIGH = 1300  # from this height on everything takes a step up
_LARGE_TITLES = "FadeLabel#title { font-size: 26pt; } FadeLabel#score { font-size: 42pt; }"
_EMBLEMS = {
    BattleRules.STANDARD: "swords", BattleRules.ROUND_MODE: "history",
    BattleRules.LUNATIC_DRAFT: "ban", BattleRules.DRAFT_MODE: "question",
    BattleRules.NO_DUPLICATE_CLASSES: "paths",
}


class _RulesCard(Card):
    """One of the Battle Rules. The whole card can be tapped."""

    def __init__(self, battle_rules: BattleRules) -> None:
        super().__init__(_EMBLEMS[battle_rules])
        self.setProperty(OWN_DENSITY, True)  # its margins keep clear of the emblem
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.box = QCheckBox(NAMES[battle_rules])
        self.box.setAccessibleDescription(LINES[battle_rules])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(74, 11, 14, 11)  # the emblem is to the left
        layout.setSpacing(3)
        layout.addStretch()
        layout.addWidget(self.box)
        layout.addWidget(wrapped(LINES[battle_rules], "muted"))
        layout.addStretch()
        self.setMinimumHeight(78)
        self.box.toggled.connect(self.chosen.to)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
                event.position().toPoint()):
            self.box.setFocus()
            self.box.click()


def tick(button: Button, text: str, on: bool) -> None:
    """A chosen button says so by its shape too, not only by its colour."""
    button.setChecked(on)
    button.setText(f"✓ {text}" if on else text)


class _OptionRow(QWidget):
    """One option of the room, with a mark where no source settles it."""

    chosen = Signal(object)

    def __init__(self, option: Option) -> None:
        super().__init__()
        self.option = option
        self.buttons: dict[object, Button] = {}
        for value, text in option.values:
            button = Button(text, checkable=True)
            button.setAccessibleName(f"{option.title}: {text}")
            button.setMinimumWidth(64)
            button.clicked.connect(lambda _=False, v=value: self.chosen.emit(v))
            self.buttons[value] = button
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        head = QLabel(option.title)
        head.setStyleSheet("font-weight: 600;")
        layout.addWidget(row_of(head, Tag(CHECK, "question", "accent"), gap=10)
                         if option.check else head)
        if option.check:
            layout.addWidget(wrapped(option.check, "muted"))
        layout.addWidget(row_of(*self.buttons.values()))

    def show_value(self, value: object) -> None:
        for (given, text) in self.option.values:
            tick(self.buttons[given], text, given == value)


class _Face(QWidget):
    """A hero who is gone: the face, faded and crossed, with the name below."""

    def __init__(self, hero: Hero | None, name: str, why: str, pictures: HeroPictures,
                 large: bool) -> None:
        super().__init__()
        self._hero, self._name, self._pictures = hero, name, pictures
        self._face = 84 if large else 56
        self.setFixedSize(QSize(122, 134) if large else QSize(82, 96))
        self.setToolTip(f"{name}. {why}")
        self.setAccessibleName(self.toolTip())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        face = QRect((self.width() - self._face) // 2, 0, self._face, self._face)
        if self._hero is not None:
            painter.setOpacity(0.5)
            self._pictures.icon(self._hero).paint(painter, face)
            painter.setOpacity(1)
        corner = QPointF(face.right() - 9, face.bottom() - 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour("window"))
        painter.drawEllipse(corner, 11, 11)
        icons.draw(painter, "ban", QRectF(corner.x() - 10, corner.y() - 10, 20, 20),
                   colour("danger"), 2.4)
        painter.setPen(colour("muted"))
        words = QRect(0, self._face + 3, self.width(), self.height() - self._face - 3)
        lines = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        font = self.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        painter.setFont(font)
        painter.drawText(words, lines | Qt.TextFlag.TextWordWrap, self._name)


def _panel(gap: int = 8) -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame(objectName="panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 14, 18, 16)
    layout.setSpacing(gap)
    return panel, layout


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()


class MockPage(QWidget):
    """`draft_page` gives the Draft page of now, on which the draft of a round is."""

    draft_wanted = Signal()  # to the Draft page, where the draft of a round is
    wanted = Signal()  # a round has ended: show this page

    def __init__(self, drafts: DraftRepository, settings: AppSettings, catalog: HeroCatalog,
                 pictures: HeroPictures, draft_page: Callable[[], QWidget]) -> None:
        super().__init__()
        self._drafts, self._settings = drafts, settings
        self._pictures, self._draft_page = pictures, draft_page
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self.classes = {hero.id: hero.hero_class for hero in catalog.heroes}
        self._known, self._ranked = load_rules(), current_rules()
        self._profile_id: int | None = None
        self.kept = Options()
        self.standing: Standing | None = None
        self.first: Side | None = None  # who picks first in the next round, if that was said
        self.correcting = False  # the options of the open match are being put right
        self.room = Room()  # as it is on the screen
        self._large = False

        self.title = FadeLabel(22, objectName="title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.sentence = wrapped(name="muted")
        self.sentence.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.pages = QStackedWidget()
        self._rules = self._rules_page()
        self._match = self._match_page()
        self.draft_mode = DraftModeView(draft_page, catalog, pictures)
        for page in (self._rules, self._match, self.draft_mode):
            self.pages.addWidget(page)

        self.leave_button = Button()
        self.leave_button.clicked.connect(self._leave)
        self.options_button = Button("Change the options")
        self.options_button.clicked.connect(self._correct)
        self.again_button = Button()
        self.again_button.clicked.connect(self._play_again)
        self.next_button = Button(objectName="primary")
        self.next_button.clicked.connect(self._next)
        self.next_button.setMinimumHeight(44)
        self.why_not = wrapped(name="muted")  # what stands in the way of the next round
        self.why_not.setAlignment(Qt.AlignmentFlag.AlignRight)
        foot = QHBoxLayout()
        foot.setSpacing(12)
        foot.addWidget(row_of(self.leave_button, self.options_button, self.again_button), 1)
        foot.addWidget(self.next_button, 0, Qt.AlignmentFlag.AlignBottom)

        column = QWidget()
        column.setMaximumWidth(_WIDEST)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        for part in (self.title, self.sentence):
            layout.addWidget(part)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.why_not)
        layout.addLayout(foot)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 10, 16, 6)
        outer.addStretch(1)
        outer.addWidget(column, 1000)
        outer.addStretch(1)

    # The Battle Rules

    def _rules_page(self) -> QWidget:
        self.cards = {rules: _RulesCard(rules) for rules in BattleRules}
        choice = QButtonGroup(self)
        choice.setExclusive(True)
        names = QWidget()
        column = QVBoxLayout(names)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        for battle_rules, card in self.cards.items():
            choice.addButton(card.box)
            card.box.clicked.connect(lambda _=False, r=battle_rules: self._choose(
                self.room.with_rules(r)))
            column.addWidget(card)
        column.addStretch()

        self.saved_row = QWidget()
        saved = QVBoxLayout(self.saved_row)
        saved.setContentsMargins(0, 0, 0, 0)
        self._saved = QVBoxLayout()
        saved.addWidget(QLabel("SAVED", objectName="caption"))
        saved.addLayout(self._saved)

        panel, inside = _panel(14)
        self.rows: dict[str, _OptionRow] = {}
        self._options = QVBoxLayout()
        self._options.setSpacing(16)
        inside.addLayout(self._options)
        self.friend = QLineEdit(placeholderText="Name of your opponent, if you like")
        self.friend.setMaxLength(MAX_NAME)
        self.friend.setAccessibleName("Name of your opponent. It stays on this PC.")
        self.friend.editingFinished.connect(
            lambda: self._choose(replace(self.room, friend=self.friend.text().strip())))
        inside.addWidget(self.friend)
        self.save_name = QLineEdit(placeholderText="Save these options under a name")
        self.save_name.setMaxLength(MAX_NAME)
        self.save_name.setAccessibleName("Save these options under a name")
        self.save_name.returnPressed.connect(self._save_as)
        self.save_button = Button("Save")
        self.save_button.clicked.connect(self._save_as)
        self.forget_button = Button(icon("delete"), "")
        self.forget_button.clicked.connect(self._forget)
        naming = QHBoxLayout()
        naming.addWidget(self.save_name, 1)
        naming.addWidget(self.save_button)
        naming.addWidget(self.forget_button)
        inside.addLayout(naming)
        inside.addStretch()

        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(0, 8, 6, 0)
        outer.setSpacing(GAP)
        outer.addWidget(self.saved_row)
        self._two = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._two.setSpacing(GAP)
        self._two.addWidget(names, 1)
        self._two.addWidget(panel, 1)
        outer.addLayout(self._two)
        outer.addStretch(1)
        return scrolled(body)

    def _show_rules(self) -> None:
        open_ = self.standing is not None
        self.title.setText("Change the options" if open_ else "Battle Rules")
        self.sentence.setText(
            "They count from now on, also for a round that has begun." if open_ else
            "Choose what is set in your Mock Battle room.")
        for battle_rules, card in self.cards.items():
            on = battle_rules is self.room.battle_rules
            card.box.setChecked(on)
            card.setVisible(on or not open_)  # another mode is another match
        wanted = options(self.room.battle_rules)
        if [row.option for row in self.rows.values()] != list(wanted):
            _clear(self._options)
            self.rows = {}
            for option in wanted:
                row = _OptionRow(option)
                row.chosen.connect(lambda value, name=option.field: self._choose(
                    replace(self.room, **{name: value})))
                self.rows[option.field] = row
                self._options.addWidget(row)
        for name, row in self.rows.items():
            row.show_value(getattr(self.room, name))
        if not self.friend.hasFocus():
            self.friend.setText(self.room.friend)
        self._show_saved()
        self.next_button.setText("Use these options" if open_ else
                                 "Start Round 1" if self.room.best_of > 1 else "Start the draft")

    def _show_saved(self) -> None:
        _clear(self._saved)
        same = self._saved_as()
        buttons = []
        for name, room in self.kept.saved.items():
            button = Button(checkable=True)
            button.setToolTip(room.name)
            tick(button, name, name == same)
            button.clicked.connect(lambda _=False, chosen=room: self._choose(chosen))
            buttons.append(button)
        self._saved.addWidget(row_of(*buttons))
        open_ = self.standing is not None
        self.saved_row.setVisible(bool(buttons) and not open_)
        for part in (self.save_name, self.save_button):
            part.setVisible(same is None and not open_)
        self.forget_button.setVisible(same is not None and not open_)
        self.forget_button.setText(f"Delete “{same}”")

    def _saved_as(self) -> str | None:
        return next((name for name, room in self.kept.saved.items() if room == self.room), None)

    def _choose(self, room: Room) -> None:
        self.room = room
        if not self.correcting:
            self._store(replace(self.kept, last=room), quietly=True)
        self._show_rules()

    def _save_as(self) -> None:
        name = " ".join(self.save_name.text().split())
        if not name:
            self.save_name.setFocus()
            return
        others = {old: room for old, room in self.kept.saved.items() if old != name}
        if self._store(replace(self.kept, saved=dict(
                list((others | {name: self.room}).items())[-MOST_SAVED:]))):
            self.save_name.clear()
        self._show_saved()

    def _forget(self) -> None:
        same = self._saved_as()
        self._store(replace(self.kept, saved={
            name: room for name, room in self.kept.saved.items() if name != same}))
        self._show_saved()

    # The match

    def _match_page(self) -> QWidget:
        self.score = FadeLabel(34, objectName="score")
        self.score.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.score.setTextFormat(Qt.TextFormat.PlainText)
        self._rounds = QHBoxLayout()

        self.asking, inside = _panel()
        self.question = wrapped(name="heroName")
        self.results = {result: Button(checkable=True) for result in (WON, LOST)}
        for result, button in self.results.items():
            button.setMinimumHeight(44)
            button.clicked.connect(lambda _=False, r=result: self._say_result(r))
        inside.addWidget(self.question)
        inside.addWidget(row_of(*self.results.values()))

        self.choosing, inside = _panel()
        self.who_first = wrapped(name="heroName")
        self.first_hint = wrapped(name="muted")
        self.firsts = {side: Button(checkable=True) for side in Side}
        for side, button in self.firsts.items():
            button.setMinimumHeight(44)
            button.clicked.connect(lambda _=False, s=side: self._say_first(s))
        inside.addWidget(self.who_first)
        inside.addWidget(self.first_hint)
        inside.addWidget(row_of(*self.firsts.values()))

        self.gone, self._gone = _panel(10)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 4, 6, 0)
        layout.setSpacing(GAP)
        layout.addWidget(self.score)
        layout.addLayout(self._rounds)
        self._asked = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._asked.setSpacing(GAP)
        for part in (self.asking, self.choosing):
            self._asked.addWidget(part, 1)
        layout.addLayout(self._asked)
        layout.addWidget(self.gone)
        layout.addStretch(1)
        return scrolled(body)

    def _show_match(self) -> None:
        now, room = self.standing.next, self.standing.next.room
        running, number = self.running, now.number
        over = now.over and running is None
        mine, theirs = now.score
        rounds = f"{room.name}, best of {room.best_of}" if room.best_of > 1 else room.name
        if over:
            self.title.setText("You won the Mock Battle" if mine > theirs else
                               f"{room.opponent} won the Mock Battle")
        elif running is not None:
            self.title.setText(f"Round {running.number} is being drafted")
        else:
            self.title.setText(f"Round {number} comes next")
        self.sentence.setText(rounds + ("" if over or room.best_of == 1 else
                                        f". Whoever wins {room.needed} rounds first wins."))
        self.score.setText(f"You {mine} : {theirs} {room.opponent}")

        _clear(self._rounds)
        self._rounds.addStretch(1)
        words = {True: ("won", "done", "accent"), False: ("lost", "close", "secondary"),
                 None: ("open", "question", "muted")}
        for n, played in enumerate(now.before if room.best_of > 1 else (), 1):
            word, emblem, tone = words[played.won]
            self._rounds.addWidget(Tag(f"Round {n} {word}", emblem, tone))
        self._rounds.addStretch(1)

        last = self.standing.last
        self.asking.setVisible(last is not None and running is None)
        if last is not None:
            self.question.setText(
                f"Who won Round {number - 1}?" if room.best_of > 1 else "Who won?")
            for result, name in ((WON, "I won"), (LOST, f"{room.opponent} won")):
                tick(self.results[result], name, last.result == result)

        ready = running is None and not over and not self.standing.undecided
        self.choosing.setVisible(ready and number > 1)
        self.who_first.setText(f"Who picks first in Round {number}?")
        self.first_hint.setText({
            True: f"You lost Round {number - 1}, so you choose.",
            False: f"{room.opponent} lost Round {number - 1} and chooses.",
            None: "The game shows it."}[now.i_choose_first]
            + " If you do not know yet, you are asked in the draft.")
        for side, name in ((Side.MINE, "I pick first"),
                           (Side.THEIRS, f"{room.opponent} picks first")):
            tick(self.firsts[side], name, side is self.first)
        self._show_gone(running or now, ready or running is not None)

        self.next_button.setText(
            "Play again" if over else "Go to the draft" if running is not None else
            f"Start Round {number}" if room.best_of > 1 else "Start the draft")
        waiting = running is not None and not self._draft_page().draft.actions
        self.again_button.setText("Not now" if waiting else f"Play Round {number - 1} again"
                                  if room.best_of > 1 else "Draft it again")
        self.again_button.setVisible(waiting or last is not None and running is None)

    def _show_gone(self, now: Round, wanted: bool) -> None:
        _clear(self._gone)
        lists = [(f"Lunatic Ban list, for Round {now.number} only", now.lunatic_ban_list),
                 ("Pre-banned, for all rounds", now.earlier_pre_bans)]
        lunatic = lists[0][1]
        lists[1] = lists[1][0], {hero: why for hero, why in lists[1][1].items()
                                 if hero not in lunatic}
        shown = [(title, heroes) for title, heroes in lists if heroes]
        self.gone.setVisible(wanted and bool(shown))
        for title, heroes in shown:
            self._gone.addWidget(wrapped(f"{title}: {len(heroes)}"))
            self._gone.addWidget(row_of(*(
                _Face(self._heroes.get(hero), self._draft_page()._name(hero), why,
                      self._pictures, self._large) for hero, why in heroes.items()), gap=6))
        if shown and now.spends_picks:
            self._gone.addWidget(wrapped(
                f"The ten heroes picked in Round {now.number} will be banned in "
                f"Round {now.number + 1}. Keep somebody for it.", "muted"))

    def _say_result(self, result: str) -> None:
        last = self.standing.last
        save(self, lambda: self._drafts.describe(self._profile_id, last.id, result, last.note))
        self.first = None
        self.refresh()

    def _say_first(self, side: Side) -> None:
        self.first = None if self.first is side else side
        self.refresh()

    # Going on

    @property
    def running(self) -> Round | None:
        """The round of the open match whose draft is on the Draft page."""
        now = self._draft_page().draft.mock
        return now if now and self.kept.open and now.match == self.kept.open[0] else None

    def _next(self) -> None:
        now = self.standing.next if self.standing else None
        if self.correcting:
            self._take_correction()
        elif now is None or now.over and self.running is None:  # a new match
            room = now.room if now else self.room
            match = new_match()
            if self._store(replace(self.kept, last=room, open=(match, room))):
                self._start(Round(match, room))
        elif self.running is not None:
            self.draft_wanted.emit()
        else:
            self._start(now)

    def _start(self, now: Round) -> None:
        self._store(replace(self.kept, begun=now.number), quietly=True)
        self._begin(now)
        self.refresh()
        if now.room.battle_rules is not BattleRules.DRAFT_MODE:
            self.draft_wanted.emit()

    def _begin(self, now: Round) -> None:
        """Put an empty draft with the rules of this round on the Draft page."""
        page, first, self.first = self._draft_page(), self.first, None
        page._begin_anew()
        page._change(Draft.for_round(now, self._ranked, page.draft.league, self.classes))
        if first is not None:
            page.set_first(first)
        page._first_known = first is not None or now.room.battle_rules is BattleRules.DRAFT_MODE

    def _not_now(self) -> None:
        """Leave a round without a step, for example to play a Rank Battle first."""
        self._store(replace(self.kept, begun=0))
        self._draft_page()._begin_anew()
        self.refresh()

    def _play_again(self) -> None:
        """The last round once more; its new draft takes the place of the old one."""
        if self.running is not None:
            self._not_now()
            return
        now = self.standing.next
        self._start(replace(now, before=now.before[:-1]))

    def _correct(self) -> None:
        self.correcting, self.room = True, self.kept.open[1]
        self.refresh()

    def _take_correction(self) -> None:
        match, _ = self.kept.open
        if not self._store(replace(self.kept, last=self.room, open=(match, self.room))):
            return
        self.correcting = False
        if (running := self.running) is not None:
            page = self._draft_page()
            page._change(page.draft.under(replace(running, room=self.room), self._ranked))
        self.refresh()

    def _leave(self) -> None:
        """Back from the correction, or the end of this match. Its drafts stay."""
        if self.correcting:
            self.correcting = False
        elif self.standing.next.over or not (self.standing.next.before or self.running) or (
                QMessageBox.question(
                    self, "Mock Battle", "End this Mock Battle here? Its drafts stay in My "
                    "drafts, but its score cannot be continued.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes):
            self._store(replace(self.kept, open=None, begun=0))
            if not self._draft_page().draft.actions:
                self._draft_page()._begin_anew()
        self.refresh()

    def round_ended(self) -> None:
        """The Draft page has kept a draft: if it was a round of this match, come back."""
        def look() -> None:  # once the next draft has taken its place there
            if self.running is None:
                self.refresh()
                self.wanted.emit()

        if self.running is not None:
            QTimer.singleShot(0, self, look)

    # Showing it

    def load(self, profile_id: int) -> tuple[Options, list[StoredDraft]]:
        return load_options(self._settings, profile_id), self._drafts.history(profile_id)

    def show_profile(self, profile_id: int, loaded=None) -> None:
        options_, ended = loaded or self.load(profile_id)
        if profile_id != self._profile_id:
            self.correcting, self.first = False, None
        self._profile_id = profile_id
        self._take(options_, ended)
        page = self._draft_page()
        if page.draft.mock is not None and not page.draft.classes:  # read from the store
            page.draft = replace(page.draft, classes=self.classes)
            page.refresh()
        elif (self.standing is not None and not page.draft.actions and self.running is None
              and self.kept.begun == self.standing.next.number and not self.standing.next.over):
            self._begin(self.standing.next)
            self._render()

    def _take(self, options_: Options, ended: list[StoredDraft]) -> None:
        self.kept = options_
        self.standing = (standing(*options_.open, ended, self._known) if options_.open else None)
        self.correcting = self.correcting and self.standing is not None
        if not self.correcting:
            self.room = options_.last
        self._render()

    def refresh(self) -> None:
        if self._profile_id is None:
            return
        try:
            self._take(*self.load(self._profile_id))
        except sqlite3.Error:
            log.warning("The Mock Battle could not be read", exc_info=True)

    def _render(self) -> None:
        if self._profile_id is None:
            return
        running = self.running
        choosing = self.standing is None or self.correcting
        page = (self._rules if choosing else self.draft_mode if running is not None
                and running.room.battle_rules is BattleRules.DRAFT_MODE else self._match)
        self.pages.setCurrentWidget(page)
        busy = bool(self._draft_page().draft.actions) and running is None
        self.why_not.setText("Another draft is open on the Draft page. End it first."
                             if busy and not self.correcting else "")
        if page is self._rules:
            self._show_rules()
        elif page is self._match:
            self._show_match()
            if self.standing.undecided and running is None:
                self.why_not.setText("First say who won.")
        else:
            self.title.setText(running.room.name)
            self.sentence.setText("The app does not know the gear the game gives these heroes.")
            self.draft_mode.refresh()
        self.why_not.setVisible(bool(self.why_not.text()))
        self.next_button.setVisible(page is not self.draft_mode)
        self.next_button.setEnabled(self.why_not.isHidden())
        self.again_button.setVisible(page is self._match and not self.again_button.isHidden())
        self.again_button.setEnabled(not busy)
        self.options_button.setVisible(page is not self._rules and (
            running is not None or not self.standing.next.over))
        self.leave_button.setVisible(self.standing is not None)
        self.leave_button.setText("Back" if self.correcting else "Other Battle Rules")

    def _store(self, options_: Options, quietly: bool = False) -> bool:
        def write() -> None:
            save_options(self._settings, self._profile_id, options_)

        done = save_quietly(write) if quietly else save(self, write)
        if done:
            self.kept = options_
        return done

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    # Shape

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wide, high = self.width(), self.height()
        large = is_large(wide, high) or wide >= _SIDE_BY_SIDE and high >= _HIGH
        if large != self._large:  # an upright monitor has the room, and is read from afar
            self._large = large
            self.setStyleSheet(LARGE_TEXT + _LARGE_TITLES if large else "")
            self._render()
        for row in (self._two, self._asked):
            row.setDirection(QBoxLayout.Direction.LeftToRight
                             if wide >= _SIDE_BY_SIDE and (wide > high or row is self._asked)
                             else QBoxLayout.Direction.TopToBottom)

    def minimumSizeHint(self) -> QSize:
        return super().minimumSizeHint().boundedTo(QSize(600, 440))
