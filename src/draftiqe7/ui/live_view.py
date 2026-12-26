"""Live mode: the face of a running draft. One step at a time, in large words.

It holds no draft of its own. It shows what the draft page knows, and every tap calls the
same method as the detailed screen does. While it is in view it borrows the page's search
field, hero list, messages and note, so that typing, nicknames, unlisted heroes, corrections
and saving are the very same ones.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from html import escape

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QAction, QFontMetricsF
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.asking.after import why
from draftiqe7.asking.told import Reply
from draftiqe7.coach.model import Advice, FightPlan, Go, Suggestion
from draftiqe7.coach.shape import STYLE_NAMES
from draftiqe7.db.drafts import LOST, WON
from draftiqe7.draft.choices import Target
from draftiqe7.draft.outcome import ANSWERS, offered
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.draft.warfare import NONE_SHOWN, OTHER, Shown
from draftiqe7.ui.advice_panel import Reader, brief, guess_text, headings
from draftiqe7.ui.asking import Faces, QuestionCard, WhyPanel
from draftiqe7.ui.cards import Lineup, sized
from draftiqe7.ui.controls import Button, FadeLabel
from draftiqe7.ui.fight_view import (
    LINES,
    PLACES,
    SPOT_WORDS,
    FightView,
    lines_of_plan,
    says_something,
)
from draftiqe7.ui.icons import icon
from draftiqe7.ui.live_parts import INK, STEP_MS, THIRD, Band, Board, Option, TeamRow
from draftiqe7.ui.practice_parts import PracticeBar, PracticeStart
from draftiqe7.ui.rules_dialog import RulesDialog
from draftiqe7.ui.theme import COLOURS, PAGE, pick, title_font

CLOSE = "Close call"
GENERAL = "General choice"
MINE, THEIRS = Side.MINE, Side.THEIRS
DO = {Go.REVIEW: "Open the review", Go.ROSTER: "Open Heroes", Go.STATISTICS: "Open Statistics",
      Go.TOP_PLAYERS: "Use the top players' matches", Go.DATA: "Get hero data"}
LEAST_BOARD = 330  # below this height the suggestions have no room for a list under them
WORKED = "What worked? For example: “My first hit took out their healer.”"
HAPPENED = "What happened? For example: “I sent my hero into that one, and it died.”"


# The honest word about the suggestions, before the first pick. Said once.
OWN_WAY = ("The suggestions are not good enough yet. Don't trust one? Go your own way, and tell us "
           "why. That is what helps most.")


class Stage(Enum):
    PRACTICE = "a practice draft begins"
    RULE = "which Warfare Rule"
    FIRST = "who picks first"
    CHOOSE = "enter a hero"
    END = "after the draft"


# The order of the steps. The first one that is open is the one to show, so a step that comes
# before others, like the rule of a match, is one more line above them.
OPEN = (
    (Stage.PRACTICE, lambda page: page.practice.on and not page.practice.started),
    (Stage.END, lambda page: page.target is None),
    (Stage.RULE, lambda page: page.rule_open),
    (Stage.FIRST, lambda page: page.first_pick_open),
    (Stage.CHOOSE, lambda page: True),
)


@dataclass(frozen=True)
class Step:
    """What the player is asked to do now, in words."""

    title: str
    hint: str
    side: Side | None  # whose step it is; None: neither
    note: str = ""  # something about this very step that changes what to tap


def protected_place(draft: Draft, place: int) -> bool:
    return place in (draft.rules["protected_picks"].value or [])


def step_of(draft: Draft, target: Target | None, name, *, ask_first: bool = False,
            ask_rule: bool = False,
            result: str | None = None, plan=None, fight: FightPlan | None = None,
            why: str = "", practising: bool = False, asking: bool = False) -> Step:
    """The words for this moment. The order of the steps is the draft's own.

    `why`: the reason of the hero being corrected. In a small window it is read here.
    """
    if target is None:
        if practising:
            if says_something(fight):
                return Step((PLACES if fight.places else LINES).upper(),
                            "Your plan for the fight. This was practice: nothing is saved.",
                            None)
            return Step("PRACTICE OVER", "These are the two teams. Nothing is saved.", None)
        if result is None and says_something(fight):
            return Step((PLACES if fight.places else LINES).upper(),
                        "Place them like this. When the battle is over, tap Won or Lost."
                        if fight.places else "When the battle is over, tap Won or Lost.", None)
        if result is None:
            return Step("WON OR LOST?", "When the battle is over, tap how it ended.", None)
        if asking:
            return Step("WHAT DO YOU SAY?", "Tap an answer, or skip. What you know is what the "
                        "suggestions lack.", None)
        return Step("HOW DID IT GO?", "Tap what fits, or write a few words. You can also "
                    "leave this empty.", None)
    if ask_rule:
        return Step("WARFARE RULE", "The game shows it before the pre-bans. Tap the one you "
                    "see.", None)
    if ask_first:
        return Step("WHO PICKS FIRST?", "Look at the game, then tap.", None)
    mine, kind = target.side is MINE, target.kind
    if target.place is not None:
        wrong = name(draft.actions[target.place].hero)
        what = {Kind.PRE_BAN: "PRE-BAN", Kind.PICK: "PICK", Kind.FINAL_BAN: "BAN"}[kind]
        return Step(f"CHANGE {'YOUR' if mine else 'THEIR'} {what}",
                    f"Tap the hero who belongs there instead of {wrong}.", target.side,
                    f"Why {wrong}? {why}" if why else "")
    done = len(draft.chosen(kind, target.side))
    if kind is Kind.PRE_BAN:
        every = draft.rules.pre_bans(draft.league).value or done + 1
        count = f"{done + 1} of {every}. " if done < every else ""
        return Step("YOUR PRE-BANS" if mine else "THEIR PRE-BANS", count + (
            "Tap whom you ban in the game." if mine else "Tap whom they banned."), target.side)
    if kind is Kind.FINAL_BAN:
        return (Step("BAN THIS", "Ban this hero in the game, then tap the picture.", MINE)
                if mine else
                Step("WHOM DID THEY BAN?", "Tap your hero who is banned in the game.", THEIRS))
    return _pick_step(draft, target, done, name, plan)


def _pick_step(draft: Draft, target: Target, done: int, name, plan) -> Step:
    turn, mine = draft.turn(), target.side is MINE
    left = turn.left if turn and turn.kind is Kind.PICK and turn.side is target.side else 1
    before = draft.actions[-1] if draft.actions else None
    more = " MORE" if before and before.kind is Kind.PICK and before.side is target.side else ""
    if mine:
        title = "YOUR PICK" if left == 1 and not more else f"YOU PICK {left}{more}"
    else:
        title = f"OPPONENT PICKS {left}{more}"
    hint = (f"Pick {done + 1} of {draft.rules.team_size}. "
            + ("Tap whom you take." if mine else "Tap whom they take."))
    note = ""
    if mine:
        third = plan.third if plan and plan.third and plan.third not in draft.picks(MINE) else None
        if protected_place(draft, done + 1):
            note = "This is your third pick: it gets Ban Protection."
        elif left > 1 and protected_place(draft, done + 2):
            note = (f"After this, tap {name(third)}: the third pick gets Ban Protection."
                    if third else "The next one is your third pick: it gets Ban Protection.")
        elif plan and plan.fixed:
            note = f"You cannot ban {', '.join(map(name, plan.fixed))}: Ban Protection."
    return Step(title, hint, target.side, note)


def third_due(draft: Draft) -> bool:
    """Whether the protected place is filled in this very turn."""
    place, turn = len(draft.picks(MINE)) + 1, draft.turn()
    return protected_place(draft, place) or (
        turn is not None and turn.left > 1 and protected_place(draft, place + 1))


def in_order(advice: Advice, draft: Draft) -> tuple[Suggestion, ...]:
    """The suggestions as they are shown: as the coach ranks them, but the hero meant for the
    third place comes first when that place is due, and second just before."""
    found = advice.suggestions
    third = advice.plan.third if advice.plan else None
    keep = next((s for s in found if s.hero == third), None)
    if (keep is None or advice.target is None or advice.target.kind is not Kind.PICK
            or not third_due(draft)):
        return found
    others = [s for s in found if s is not keep]
    if protected_place(draft, len(draft.picks(MINE)) + 1):
        return (keep, *others)
    return (others[0], keep, *others[1:]) if found[0] is keep and others else found


def option_of(number: int, suggestion: Suggestion, advice: Advice, draft: Draft, hero, name,
              styles: tuple[str, ...] = ()) -> Option:
    """A suggestion as a card: who, one reason, and at most a word of warning."""
    kind = advice.target.kind
    marks = [mark for on, mark in (
        (kind is Kind.PICK and advice.plan is not None and third_due(draft)
         and advice.plan.third == suggestion.hero, THIRD),
        (number == 1 and (advice.close or kind is Kind.FINAL_BAN and advice.caution), CLOSE),
        (suggestion.general, GENERAL)) if on]
    words = suggestion.headline or (brief(suggestion.reasons[0]) if suggestion.reasons else "")
    tag, *shorter = headings(kind, styles) if number == 1 else (str(number),)
    return Option(suggestion.hero, hero(suggestion.hero), name(suggestion.hero), words,
                  tag, tuple(marks), number, tuple(shorter))


class StyleMenu(QMenu):
    """Several can be ticked, so it stays open until the player taps beside it."""

    def mouseReleaseEvent(self, event) -> None:
        action = self.actionAt(event.position().toPoint())
        if action is not None and action.isCheckable():
            action.trigger()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        action = self.activeAction()
        if action is not None and action.isCheckable() and event.key() in (
                Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            action.trigger()
        else:
            super().keyPressEvent(event)


class RuleButton(Button):
    """One Warfare Rule: its name and the game's own words below it."""

    def __init__(self, rule: Shown, words: str) -> None:
        super().__init__("")
        self.rule = rule
        self.setAccessibleName(f"{rule.name}. {words}")
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.name, self.words = QLabel(rule.name), QLabel(words)
        inside = QVBoxLayout(self)
        inside.setContentsMargins(16, 10, 16, 10)
        inside.setSpacing(4)
        inside.addStretch()
        for label in (self.name, self.words):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            inside.addWidget(label)
        inside.addStretch()
        self.name.setStyleSheet(f"color: {COLOURS['accent']};")
        self.name.setFont(title_font(19))
        self.words.setFont(sized(self.words.font(), 1.5))

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint()

    def minimumSizeHint(self) -> QSize:
        line = QFontMetricsF(self.words.font()).height()
        return QSize(140, round(24 + QFontMetricsF(self.name.font()).height() + 3 * line))


class LiveView(QWidget):
    """`page` is the DraftPage it belongs to."""

    def __init__(self, page) -> None:
        super().__init__()
        self._page = page
        self.step = Step("", "", None)
        # Whose reasons are open. Nobody's: where the plan or their playstyle comes from.
        self.reading: tuple[Suggestion | None, str] | None = None
        self._advice: Advice | None = None  # the last one; what it says of the teams stays
        self._narrowing = False  # a filter was just set, so the list goes before the pictures
        self._board_was = 640  # its height before the next suggestions are there
        self._last = Stage.CHOOSE
        self._shown: tuple[Suggestion, ...] = ()
        self.borrowing = False
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAccessibleName("Live draft")

        self.style_button = Button(icon("bolt"), "")
        self.style_button.clicked.connect(self._choose_style)
        self.rule_button = Button(icon("shield"), "")
        self.rule_button.clicked.connect(self._choose_rule)
        self.new_button = Button(icon("finish"), "New draft",
                                 toolTip="Keep this draft in My drafts and start a new one")
        self.new_button.clicked.connect(page.end_draft)
        self.details_button = Button(icon("info"), "Details",
                                     toolTip="Everything about this draft on one screen")
        self.details_button.clicked.connect(lambda _=False: page.show_live(False))
        self.rules_button = Button(icon("question"), "Rules",
                                   toolTip="Warfare Rules, and how a battle goes on")
        self.rules_button.clicked.connect(self.show_rules)
        self.banner = PracticeBar()
        self.banner.stopped.connect(page.practice.stop)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(self.style_button)
        bar.addWidget(self.rule_button)
        self.room = QLabel(objectName="muted")  # Battle Rules, round and score of a Mock Battle
        bar.addWidget(self.room)
        # After an own way, and only while nobody has said why. It has its place in the bar
        # whether it is there or not, so nothing ever moves because of it.
        self.why_button = Button(icon("question"), "Why?",
                                 toolTip="You went your own way. Tell us why, if you like")
        self.why_button.clicked.connect(self._open_why)
        self.why_button.hide()
        bar.addWidget(self.banner, 1)
        bar.addStretch()
        bar.addWidget(self.why_button)
        bar.addWidget(self.rules_button)
        bar.addWidget(self.new_button)
        bar.addWidget(self.details_button)

        self.teams = {side: TeamRow(side, page._pictures) for side in Side}
        self._teams = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._teams.setSpacing(6)
        for row in self.teams.values():
            row.wanted.connect(page.choose_slot)
            row.asked.connect(self.explain_style)
            self._teams.addWidget(row, 1)

        self.band = Band()
        self.title = FadeLabel(26)
        self.title._move.setDuration(STEP_MS)
        self.title._tone.setDuration(STEP_MS)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.hint = QLabel()
        self.note = QLabel()
        for label in (self.hint, self.note):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.note.setStyleSheet(f"color: {COLOURS['accent_hover']}; font-weight: 600;")
        self.undo_button = Button(icon("undo"), "Undo", toolTip="Take back the last step (Ctrl+Z)")
        self.undo_button.clicked.connect(page.undo)
        said = QVBoxLayout()
        said.setSpacing(1)
        for label in (self.title, self.hint, self.note):
            said.addWidget(label)
        head = QHBoxLayout(self.band)
        head.setContentsMargins(20, 7, 10, 7)
        head.setSpacing(10)
        head.addLayout(said, 1)
        head.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignVCenter)

        # The same buttons as on the detailed screen, there exactly when they are there.
        self._also: dict[Button, Button] = {}
        self._actions = QWidget()
        actions = QHBoxLayout(self._actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        for original in (page.cancel_button, page.remove_button, page.skip_button,
                         page.typed_button, page.leave_button):
            also = Button(original.icon(), original.text(), toolTip=original.toolTip())
            also.setMinimumWidth(34)
            also.clicked.connect(original.click)
            self._also[original] = also
            if original not in (page.skip_button, page.typed_button):
                actions.addWidget(also)
        actions.addStretch()

        self.first = {side: Button(word, toolTip=f"Or press {key}") for side, word, key in (
            (MINE, "I pick first", "M"), (THEIRS, "Opponent picks first", "O"))}
        self._asking = QWidget()
        asking = QHBoxLayout(self._asking)
        asking.setContentsMargins(0, 0, 0, 0)
        asking.setSpacing(12)
        for side, button in self.first.items():
            button.clicked.connect(lambda _=False, s=side: self._answer_first(s))
            asking.addWidget(button, 1)

        self._ruling = QWidget()  # the Warfare Rules, large enough to find one at a glance
        self._ruling.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self._rules = QGridLayout(self._ruling)
        self._rules.setContentsMargins(0, 0, 0, 0)
        self._rules.setSpacing(10)
        self.rules: list[RuleButton] = []
        self.rules_said = QLabel(objectName="muted")
        self.rules_said.setWordWrap(True)

        self._looking = QHBoxLayout()  # where the search field and the filters stand
        self._looking.setSpacing(6)
        self.board = Board(page._pictures, page._art)
        self.board.chosen.connect(self._take)
        self.board.asked.connect(self.explain_number)
        self.nothing = QWidget()  # why there is no suggestion, and what helps
        saying = QHBoxLayout(self.nothing)
        saying.setContentsMargins(4, 0, 4, 0)
        self.nothing_text = QLabel()
        self.nothing_text.setWordWrap(True)
        self.nothing_text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.nothing_button = Button("", objectName="primary")
        self.nothing_button.clicked.connect(self._follow)
        saying.addWidget(self.nothing_text, 1)
        saying.addWidget(self.nothing_button)
        self.above_list = QLabel(objectName="muted")
        self._listing = QVBoxLayout()  # where the hero list stands
        self._listing.setSpacing(4)
        self._listing.addWidget(self.above_list)

        self.reasons = QWidget()
        why = QVBoxLayout(self.reasons)
        why.setContentsMargins(0, 0, 0, 0)
        why.setSpacing(8)
        self.reader = Reader("Reasons")
        self.enter_button = Button(icon("done", "on_accent"), "", objectName="primary")
        self.enter_button.clicked.connect(self.take_explained)
        self.back_button = Button("Back")
        self.back_button.clicked.connect(self.close_reasons)
        answers = QHBoxLayout()
        answers.addWidget(self.back_button)
        answers.addWidget(self.enter_button, 1)
        why.addWidget(self.reader, 1)
        why.addLayout(answers)

        self.fight = FightView(page._pictures, page._art, page._heroes.get, page._name)
        self.fight.asked.connect(self.explain_plan)
        faces = Faces(page._pictures, page._heroes.get, page._name, lambda: {
            hero.name: hero.id for hero in page._heroes.values()})
        self.card = QuestionCard(faces)
        self.card.answered.connect(self._answered)
        self.card.enough.connect(self._enough)
        self.card.finished.connect(self.refresh)
        self.why_panel = WhyPanel(faces, self)
        self.why_panel.answered.connect(self._answered_why)
        self.own_way = QFrame(objectName="panel")  # said once, before the first step
        saying_it = QHBoxLayout(self.own_way)
        saying_it.setContentsMargins(14, 8, 10, 8)
        self.own_way_text = QLabel(OWN_WAY)
        self.own_way_text.setWordWrap(True)
        self.own_way_text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.own_way_button = Button("Got it")
        self.own_way_button.clicked.connect(self._heard)
        saying_it.addWidget(self.own_way_text, 1)
        saying_it.addWidget(self.own_way_button)
        self.hear: Callable[[], bool] = lambda: False  # whether that is still to be said
        self.heard: Callable[[], None] = lambda: None
        self._make_end()
        self.start = PracticeStart()
        self.start.chosen.connect(self._begin_practice)
        self.start.roster_wanted.connect(lambda: page._follow(Go.ROSTER))
        self.foot = QLabel(objectName="muted")
        self.foot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

        self._layout = layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(8)
        layout.addLayout(bar)
        layout.addLayout(self._teams)
        layout.addWidget(self.band)
        self._notice_at = layout.count()  # the page's messages come here
        layout.addWidget(self._actions)
        layout.addWidget(self.own_way)
        layout.addWidget(self._asking)
        layout.addWidget(self.start)
        layout.addWidget(self._ruling)
        layout.addWidget(self.rules_said)
        layout.addLayout(self._looking)
        layout.addWidget(self.board)
        layout.addWidget(self.nothing)
        layout.addLayout(self._listing, 1)
        layout.addWidget(self.reasons, 1)
        layout.addWidget(self.fight, 1)
        layout.addWidget(self.end, 1)
        below = QHBoxLayout()  # what is seldom needed, out of the way
        below.addWidget(self.foot, 1)
        below.addWidget(self._also[page.typed_button])
        below.addWidget(self._also[page.skip_button])
        layout.addLayout(below)
        layout.addStretch()  # takes what is left where nothing else wants it

        for button in (self.style_button, self.rule_button, self.rules_button, self.new_button,
                       self.details_button, self.again_button,
                       self.done_button,
                       self.undo_button, *self._also.values(), *self.first.values(), self.nothing_button,
                       self.enter_button, self.back_button, *self.results.values(),
                       *self.answers.values(), self.next_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the keys alone
            if not button.accessibleName():
                button.setAccessibleName(button.text())
        # The rest of a double click must not reach what has come under the mouse meanwhile;
        # the page sees to that.
        self.tappable = (*self.board.cards, *(card.why for card in self.board.cards),
                         *self.first.values(), *self.results.values(), self.enter_button,
                         self.next_button, self.new_button, *self.answers.values(),
                         *self.start.buttons.values(), self.again_button,
                         self.done_button, self.banner.stop_button)

    def _make_end(self) -> None:
        page = self._page
        self.end = QWidget()
        end = QVBoxLayout(self.end)
        end.setContentsMargins(0, 0, 0, 0)
        end.setSpacing(10)
        self.results = {value: Button(word, checkable=True, toolTip=f"Or press {key}")
                        for value, word, key in ((WON, "Won", "W"), (LOST, "Lost", "L"))}
        results = QHBoxLayout()
        results.setSpacing(12)
        self.how_ended = QLabel("How did it end?")
        results.addWidget(self.how_ended)
        for value, button in self.results.items():
            button.clicked.connect(
                lambda checked, v=value: self._say_result(v if checked else None))
            results.addWidget(button, 1)
        end.addLayout(results)
        end.addWidget(self.card, 1)
        self.after = QWidget()  # comes once the result is there
        after = QVBoxLayout(self.after)
        after.setContentsMargins(0, 0, 0, 0)
        after.setSpacing(8)
        self.answers = {key: Button(words, checkable=True) for key, words in ANSWERS.items()}
        self._answers = QGridLayout()
        self._answers.setSpacing(8)
        for key, button in self.answers.items():
            button.clicked.connect(lambda _=False, k=key: page.answer_after(k))
            button.setParent(self.after)
            button.hide()
        after.addLayout(self._answers)
        self.what_happened = QLabel(HAPPENED)
        self.what_happened.setWordWrap(True)
        self.what_happened.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        after.addWidget(self.what_happened)
        self._noting = QVBoxLayout()  # where the page's note stands
        after.addLayout(self._noting)
        end.addWidget(self.after)
        self.next_button = Button("Start the next draft", objectName="primary")
        self.next_button.clicked.connect(page.end_draft)
        end.addWidget(self.next_button)
        self.again_button = Button("Again", toolTip="Another practice draft")
        self.again_button.clicked.connect(lambda _=False: page.practice.again())
        self.done_button = Button("Done", objectName="primary",
                                  toolTip="Back to your own draft")
        self.done_button.clicked.connect(lambda _=False: page.practice.stop())
        self._practised = QWidget()  # instead of the result, which practice never asks
        closing = QHBoxLayout(self._practised)
        closing.setContentsMargins(0, 0, 0, 0)
        closing.setSpacing(12)
        closing.addWidget(self.again_button, 1)
        closing.addWidget(self.done_button, 1)
        end.addWidget(self._practised)
        self.lineup = Lineup(page._pictures, page._art)
        end.addWidget(self.lineup, 1)
        end.addStretch()

    # What it borrows from the detailed screen

    def borrow(self) -> None:
        page, self.borrowing = self._page, True
        self._looking.addWidget(page.search, 1)
        self._looking.addWidget(page._filter_row)
        self._listing.addWidget(page.finding, 1)
        self._layout.insertWidget(self._notice_at, page.message)
        self._noting.addWidget(page.note)
        page.search.setPlaceholderText("Type a name, press Enter")
        chain = (page.search, *page.filter_boxes, page.show_all_button, self.board.cards[0])
        for one, after in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(one, after)
        page.empty.setMaximumHeight(240)  # what can be done about it stands right below
        self._dress()

    def give_back(self) -> None:
        self.borrowing, self.reading = False, None
        page = self._page
        page.search.setPlaceholderText("Type a hero name, press Enter")
        page.search.setStyleSheet("")
        page.note.setStyleSheet("")
        for box in page.filter_boxes:
            box.setStyleSheet("")
            box.setMinimumHeight(0)
        page.grid.set_enlarged(1.0)
        page.empty.setMaximumHeight(16_777_215)

    # Showing it

    def refresh(self) -> None:
        """After a step: what is asked for now. The suggestions follow a moment later."""
        page = self._page
        draft, target = page.draft, page.target
        self.reading, self._narrowing = None, False
        due = None
        if target is not None and self.stage is Stage.CHOOSE and target.kind is not Kind.FINAL_BAN:
            number = len(draft.chosen(target.kind, target.side))
            if target.place is not None:
                number = [n for n, action in enumerate(draft.actions) if
                          action.kind is target.kind and action.side is target.side
                          ].index(target.place)
            due = target.kind, number
        self._due = due
        self._show_teams()
        practising, waiting = page.practice.on, page.practice.waiting
        self.undo_button.setEnabled(page.practice.can_undo if practising else (
            page.undo_button.isEnabled() or page.first_pick_answered or page.rule_answered))
        self.undo_button.setVisible(self.stage is not Stage.PRACTICE)
        if self.stage is Stage.PRACTICE:
            self.start.show_state(page.practice.missing(), page.practice.figures.words,
                                  bool(page._heroes))
        if self.stage is Stage.RULE:
            self._offer_rules()
        self._fit_bar()
        self._options(())
        self._shown = ()
        self.nothing.hide()
        if self.stage is Stage.END:
            result = page._result()
            for value, button in self.results.items():
                button.setChecked(value == result)
            self._ask_after(result)
            self.card.show_asks(self._page.questions() if result is not None else [])
            self.after.setVisible(result is not None and not self.card.asks)
            sides = {hero: side for side in Side for hero in draft.picks(side)}
            self.fight.show_plan(self.plan, sides.get)
            self.next_button.setText("Start the next draft" if result else "Skip this")
            self.next_button.setObjectName("primary" if result else "")
            self.lineup.show_teams(*([(page._heroes.get(hero), page._name(hero))
                                      for hero in draft.lineup(side)] for side in Side))
        self.banner.say(page.practice.all_heroes, bool(page.practice.lent))
        self.foot.setText(page.practice.figures.words if practising else page.whose_figures())
        self.foot.setToolTip(self.foot.text())
        self.why_panel.hide()
        held = self.why_button.sizePolicy()
        held.setRetainSizeWhenHidden(page.asks() and not page.practice.on)
        self.why_button.setSizePolicy(held)
        self.why_button.setVisible(self.stage is Stage.CHOOSE and page.last_way is not None)
        self._say(None)
        stage, self._last = self._last, self.stage
        if self.stage is not stage:
            self.take_keys()
        self.list_changed()
        if waiting:  # the search field is out of view; the keys must not reach a button
            if QApplication.focusWidget() in (page.search, None):
                self.setFocus()
        elif practising and self.stage is Stage.CHOOSE and QApplication.focusWidget() is self:
            page.search.setFocus()

    def _show_teams(self) -> None:
        """Both rows, with what the last advice says about who is in them."""
        page, advice = self._page, self._advice
        target = page.target
        for side, row in self.teams.items():
            row.show_team(page.draft, page._heroes.get, page._name,
                          self._due if target is not None and target.side is side else None,
                          advice.entered if advice else {})
        guess = advice.their_style if advice and any(
            action.side is THEIRS for action in page.draft.actions) else None
        self.teams[THEIRS].show_guess(guess_text(guess) if guess else "")

    def _ask_after(self, result: str | None) -> None:
        """The answers that fit the result, two in a row."""
        asked = offered(result, self._page.went)
        for key, button in self.answers.items():
            self._answers.removeWidget(button)
            button.setChecked(key in self._page.went)
            button.setVisible(key in asked)
        for place, key in enumerate(asked):
            self._answers.addWidget(self.answers[key], place // 2, place % 2)
        self.what_happened.setText(WORKED if result == WON else HAPPENED)

    @property
    def plan(self) -> FightPlan | None:
        """The plan for the fight, if there is one to show: after the bans, before the result."""
        fight = self._advice.fight if self._advice else None
        return fight if (self.stage is Stage.END and self._page._result() is None
                         and says_something(fight)) else None

    def take_keys(self) -> None:
        """Where there is no search field, this view takes the keys itself: M or O, W or L.
        Otherwise they would go to whichever button comes next."""
        used = QApplication.focusWidget()
        if self.stage is not Stage.CHOOSE and (used is None or self._page.isAncestorOf(used)):
            self.setFocus()

    def _say(self, plan) -> None:
        page = self._page
        if self.stage is Stage.PRACTICE:
            self.step = Step("WHO PICKS FIRST?", "A practice draft. Tap one.", None)
        else:
            self.step = step_of(page.draft, page.target, page._name,
                                ask_first=self.stage is Stage.FIRST,
                                ask_rule=self.stage is Stage.RULE, result=page._result(),
                                plan=plan, fight=self.plan, why=self._why_entered(),
                                practising=page.practice.on,
                                asking=self.stage is Stage.END and bool(self.card.asks))
            if page.practice.waiting:
                self.step = replace(self.step, hint="The practice opponent is choosing.",
                                    note="")
        self.title.setText(self.step.title)
        self.title.set_ink(INK.get(self.step.side, "text"))
        self.hint.setText(self.step.hint)
        self.note.setText(self.step.note)
        self.note.setVisible(bool(self.step.note))
        self.band.show_side(self.step.side)
        self.band.setAccessibleName(f"{self.step.title} {self.step.hint}")

    @property
    def stage(self) -> Stage:
        """What this step is, read from the draft each time and never remembered."""
        return next(stage for stage, is_open in OPEN if is_open(self._page))

    @property
    def advising(self) -> bool:
        """Whether this step is one with suggestions."""
        target = self._page.target
        return (self.stage is Stage.CHOOSE and target.place is None and target.side is MINE)

    @property
    def entering(self) -> bool:
        """Whether the player enters a hero now; in practice not for the other side."""
        return self.stage is Stage.CHOOSE and not self._page.practice.waiting

    @property
    def _few(self) -> bool:
        """A final ban: every hero that can be tapped has a card."""
        return self.entering and self._page.target.kind is Kind.FINAL_BAN

    def _why_entered(self) -> str:
        """Why the hero was taken or banned whose place is being corrected."""
        target = self._page.target
        if self._advice is None or target is None or target.place is None:
            return ""
        return self._advice.entered.get(self._page.draft.actions[target.place].hero, "")

    def show_advice(self, advice: Advice) -> None:
        page, self._advice = self._page, advice
        self._show_teams()
        if self.stage is Stage.END or page.target.place is not None:
            self.refresh()  # the plan is here, or the reason of the one being corrected
            return
        if not self.advising or advice.target != page.target:
            return
        if advice.ahead:  # a place filled out of turn
            self._shown = ()
        else:
            self._shown = in_order(advice, page.draft)
        self._say(advice.plan)
        self._options(option_of(n, s, advice, page.draft, page._heroes.get, page._name,
                                self._styles())
                      for n, s in enumerate(self._shown, 1))
        said = advice.nothing if not self._shown and not self._few else None
        self.nothing.setVisible(said is not None)
        if said is not None:
            self.nothing_text.setText(said.text)
            self.nothing_button.setVisible(said.go is not None)
            self.nothing_button.setObjectName(
                "primary" if said.go in (Go.ROSTER, Go.DATA) else "")
            self.nothing_button.setText(DO.get(said.go, ""))
        self.list_changed()

    def _options(self, suggested) -> None:
        found = list(suggested)
        page = self._page
        if self._few and not page.search.text().strip():
            known = {option.hero_id for option in found}
            found += [Option(choice.hero.id, page._heroes.get(choice.hero.id), choice.hero.name)
                      for choice in page.model.items if choice.hero.id not in known]
        self.board.show_options(found, bool(found) and found[0].number == 1,
                                "Or one of these")

    def list_changed(self) -> None:
        """Something was typed, or the hero list was filled anew."""
        page = self._page
        typed = bool(page.search.text().strip())
        if (typed or self._narrowing) and self.reading is not None:
            self.reading = None
        if self._few and not typed and not self.board.options:
            self._options(())  # the other side's ban: nothing is suggested, all are shown
        for original, also in self._also.items():
            also.setVisible(not original.isHidden() and self.stage is Stage.CHOOSE and not (
                page.practice.on or self.lowest and original is page.skip_button))
        self._actions.setVisible(any(
            not also.isHidden() for also in self._also.values()
            if also.parentWidget() is self._actions))
        target = page.target
        if typed or target is None or page.practice.waiting:
            said = ""
        elif target.side is MINE:
            beside = (self.advising and bool(self.board.options)
                      and not self._narrowing)  # else the pictures are not there
            ready = "heroes" if page.practice.all_heroes else "ready heroes"
            said = ((f"Or another of your {ready}" if beside else f"Your {ready}")
                    if target.kind is Kind.PICK else "Or any other hero" if beside else "")
        else:
            said = "Met most often first" if any(
                choice.note for choice in page.model.items[:1]) else ""
        self.above_list.setText(said)
        self.fit()

    def narrowed(self) -> None:
        """A filter was set or cleared. Now the list is wanted; at the next step the
        suggestions come first again, though the filter stays."""
        self._narrowing = self._page.filtered
        self.list_changed()

    # Its shape

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._dress()
        self.fit()

    def fit_density(self) -> None:
        self._dress()
        self.fit()

    @property
    def lowest(self) -> bool:
        """So low, for the size of its letters, that only what the step needs is shown."""
        return self.height() < 350 + 10 * QFontMetricsF(self.font()).height()

    def _dress(self) -> None:
        """Sizes of letters and rows for this window."""
        wide, high = self.width(), self.height()
        low, narrow, lowest = high < 760, wide < 700, self.lowest
        large = min(wide, high) >= 1300
        step = 1.3 if large else 1.0
        base = self.font().pointSizeF()
        self._title_most = (22 if low or narrow else 32) * step
        for label, more in ((self.hint, 1 if low else 2 if narrow else 4),
                            (self.note, 1 if low else 3),
                            (self.above_list, 1), (self.what_happened, 1),
                            (self.how_ended, 1 if narrow else 4),
                            (self.nothing_text, 0 if low else 3)):
            label.setFont(sized(self.font(), (base + more) * step - base))
        self.undo_button.setFont(sized(self.font(), (base + (2 if low else 6)) * step - base, True))
        side = round((22 if low else 30) * step)
        self.undo_button.setIconSize(QSize(side, side))
        self.undo_button.setMinimumSize(
            round((104 if narrow else 130 if low else 176) * step),
            round((46 if low else 58 if narrow else 76) * step))
        for button in (*self.first.values(), *self.results.values()):
            button.setFont(title_font((17 if narrow else 22) * step))
            button.setMinimumWidth(60)
        for button in self.first.values():  # the only thing on the screen then
            button.setFixedHeight(round(max(76, min(300, high * 0.24)) * step))
        self._size_results()
        for button in (*self.answers.values(), self.next_button, self.enter_button,
                       self.back_button, self.again_button, self.done_button):
            button.setFont(sized(self.font(), (base + (1 if low or narrow else 3)) * step - base,
                                 True))
            button.setMinimumWidth(60)
            button.setFixedHeight(round((40 if low else 54) * step))
        beside = wide >= 1200
        self._teams.setDirection(QBoxLayout.Direction.LeftToRight if beside
                                 else QBoxLayout.Direction.TopToBottom)
        self._teams.setSpacing(24 if beside else 6)
        self._layout.setSpacing(4 if lowest else pick(8, 5))
        # The reasons stand below the heroes where a place is wide and high enough for them.
        talks = high >= 900 and (wide - 60) / (12 if beside else 6) >= TeamRow.TALKS_FROM
        row = 40 if lowest else 52 if low else 124 if talks else 64 if narrow else 82
        points = (12 if narrow or beside and wide < 1400 else 14) * step
        for team in self.teams.values():
            team.set_form(round((row if not beside or not low else 60) * step), not lowest, talks,
                          points)
        if self.borrowing:
            self._page.grid.set_enlarged(1.0 if lowest else 1.25)
            points = round((12 if low else 15) * step)
            for field in (self._page.search, self._page.note):
                field.setStyleSheet(f"font-size: {points}pt; padding: {5 if low else 9}px 10px;")
            for box in self._page.filter_boxes:  # beside the search field, and as high
                box.setStyleSheet("" if narrow else f"font-size: {10 if low else 12}pt;")
                box.setMinimumHeight(self._page.search.sizeHint().height())
        page = self._page
        for original, also in self._also.items():
            also.setFont(sized(self.font(), (base + (1 if low else 2)) * step - base))
            also.setText({page.skip_button: "Skip the pre-bans"}.get(original, original.text()))
        self._fit_title()
        self._fit_bar()

    def _styles(self) -> tuple[str, ...]:
        """The names of the chosen playstyles, always in the same order."""
        return tuple(name for style, name in STYLE_NAMES.items()
                     if style in self._page.playstyles)

    def _size_results(self) -> None:
        """Won and Lost: large when they are the question, one row below the plan otherwise."""
        wide, high, planned = self.width(), self.height(), self.plan is not None
        step = 1.3 if min(wide, high) >= 1300 else 1.0
        tall = ((48 if high < 760 else 64 if wide < 700 else 84) if planned else
                76 if high < 760 else 130 if high < 1300 else 170)
        for button in self.results.values():
            button.setFixedHeight(round(tall * step))
        self.how_ended.setVisible(planned and wide >= 700 and not self._page.practice.on)

    def _fit_bar(self) -> None:
        """Words on the buttons at the top, as far as there is room. "Details" keeps its own."""
        styles = self._styles()
        metrics, more = QFontMetricsF(self.style_button.font()), len(styles) - 1
        room = self.width() - 40 - 4 * 58 - metrics.horizontalAdvance(
            "RulesNew draftDetails") - (
                self.why_button.sizeHint().width() if self._page.asks() else 0)
        if self._page.practice.on:  # no New draft or Details, but the banner
            room = self.width() - 40 - 2 * 54 - 4 * 54 - metrics.horizontalAdvance("Rules")
        said = f"{styles[0]}{f' +{more}' if more > 0 else ''}" if styles else "Choose a playstyle"
        for text in ((f"Playstyle: {said}",) if styles else ()) + (said, ""):
            self.style_button.setText(text)
            if metrics.horizontalAdvance(text) <= room:
                break
        self.new_button.setText("New draft" if room > 0 else "")
        self.rules_button.setText("Rules" if room > 0 else "")
        rule, mock = self._page.draft.warfare_rule, self._page.draft.mock
        self.room.setVisible(mock is not None)
        if mock is not None:
            words = [mock.room.name]
            if mock.room.best_of > 1:
                words += [f"Round {mock.number}", "{} : {}".format(*mock.score)]
            left = room - metrics.horizontalAdvance(self.style_button.text())
            for text in (" · ".join(words), " · ".join(words[1:]) or words[0], ""):
                self.room.setText(text)
                if QFontMetricsF(self.room.font()).horizontalAdvance(text) <= left:
                    break
            self.room.setAccessibleName("Mock Battle: " + ", ".join(words))
        self.rule_button.setVisible(rule is not None)
        if rule is not None:
            left = room - metrics.horizontalAdvance(self.style_button.text()) - 60
            for text in (f"Warfare Rule: {rule.name}", rule.name, ""):
                self.rule_button.setText(text)
                if metrics.horizontalAdvance(text) <= left:
                    break
            self.rule_button.setAccessibleName(f"Warfare Rule: {rule.name}")
            self.rule_button.setToolTip(f"{rule.wording} Tap to change it.")
        self.style_button.setAccessibleName(f"Playstyle: {said}" if styles else said)
        self.style_button.setToolTip(
            ("Chosen: " + ", ".join(styles) if styles else "None is chosen, so none counts")
            + ". Tap to change it.")

    def _fit_title(self) -> None:
        """As large as the longest title may be, the same at every step."""
        room = self.width() - 34 - 40 - max(
            self.undo_button.minimumWidth(), self.undo_button.sizeHint().width())
        points = self._title_most
        while points > 13 and QFontMetricsF(title_font(points)).horizontalAdvance(
                "OPPONENT PICKS 1 MORE") > room:  # longer than "TEAM FORMATION"
            points -= 1
        self.title.setFont(title_font(points))
        self.title.setFixedHeight(round(QFontMetricsF(title_font(points)).height()))

    def fit(self) -> None:
        """Which parts are in view, and how high the pictures may be."""
        page, choosing = self._page, self.entering
        practising = page.practice.on
        self.banner.setVisible(practising)
        self.start.setVisible(self.stage is Stage.PRACTICE)
        reading = self.reading is not None
        typed = bool(page.search.text().strip())
        ended, planned = self.stage is Stage.END, self.plan is not None
        self._asking.setVisible(self.stage is Stage.FIRST)
        self.own_way.setVisible(not page.draft.actions and not practising and not reading
                                and self.hear())
        asked = self.stage is Stage.RULE
        self._ruling.setVisible(asked)
        self.rules_said.setVisible(asked and bool(self.rules_said.text()))
        if asked:
            self._place_rules()
        self.fight.setVisible(planned and not reading)
        self.end.setVisible(ended and not reading)
        self._layout.setStretchFactor(self.end, 0 if planned else 1)
        # Below the plan nothing but the question how it ended. "New draft" skips it.
        self.next_button.setVisible(not planned and not practising)
        self.card.setVisible(ended and not practising and bool(self.card.asks))
        self.new_button.setVisible(bool(page.draft.actions) and (not ended or planned)
                                   and not practising)
        self.details_button.setVisible(not practising)
        for part in (*self.results.values(), self.how_ended):
            part.setVisible(not practising)
        if practising:
            self.after.hide()
            self.why_button.hide()
        self._practised.setVisible(practising and ended)
        self._size_results()
        for team in self.teams.values():  # the plan shows them too, and needs the height
            team.setVisible(self.stage is not Stage.PRACTICE and not (planned and (self.width() < 700 or self.lowest or (
                self.width() < 1200 and self.height() < 760))))
        self.reasons.setVisible(reading)
        if self.borrowing:
            page.search.setVisible(choosing)
        finding = choosing and not reading
        # While a name is typed the matching heroes stand right below it, and nothing else.
        expected = finding and not typed and not self._narrowing and (self.advising or self._few)
        if expected and not self.board.options and not page.waiting:
            expected = False  # the advice is there and suggests nobody
        height = 0
        if expected:
            room = self._room()
            wanted = self.board.height_for(self.width(), 9999) or self._board_was
            self._board_was = wanted
            row = page.grid.minimumHeight() + self.above_list.sizeHint().height() + 14
            if self._few or room < LEAST_BOARD + row:  # no room for a list below the pictures
                height, finding = min(wanted, room), False
            else:
                height = min(wanted, room - row)
        self.board.setVisible(height > 0)
        self.board.setFixedHeight(max(0, height))
        if self.borrowing:
            page.finding.setVisible(finding)
            page._filter_row.setVisible(choosing and not self._few)
        self.hint.setVisible(not self.lowest)
        self.above_list.setVisible(finding and bool(self.above_list.text())
                                   and not self.lowest)
        if self.stage is Stage.END:
            line = QFontMetricsF(self.font()).height()  # with large text the words need more
            self.lineup.setVisible(not planned and not self.card.asks and self.height() >= (
                580 + 14 * line if page._result() else 440 + 7 * line))
        self.foot.setVisible(choosing and not self.lowest)

    def _room(self) -> int:
        """What is left between the search field and the foot."""
        margins, width = self._layout.contentsMargins(), self.width()
        teams = [team.height() for team in self.teams.values()]
        side_by_side = self._teams.direction() is QBoxLayout.Direction.LeftToRight
        used = [self.details_button.sizeHint().height(),
                teams[0] if side_by_side else sum(teams) + 6,
                self._band_height(width - margins.left() - margins.right()),
                self._page.search.sizeHint().height()]
        for part in (self._actions, self._page.message, self.own_way):
            if not part.isHidden():
                used.append(part.heightForWidth(width - margins.left() - margins.right())
                            if part is self.own_way else part.sizeHint().height())
        used.append(max([0, *(part.sizeHint().height() for part in (
            self.foot, *self._also.values()) if not part.isHidden()
            and part.parentWidget() is self)]))
        return (self.height() - margins.top() - margins.bottom() - sum(used)
                - self._layout.spacing() * (len(used) + 1))

    def _band_height(self, width: int) -> int:
        beside = width - 40 - max(self.undo_button.minimumWidth(),
                                  self.undo_button.sizeHint().width())
        words = self.title.height() + sum(
            label.heightForWidth(beside) + 1 for label in (self.hint, self.note)
            if not label.isHidden())
        return max(words, self.undo_button.minimumHeight()) + 14

    # Reasons

    def explain_number(self, number: int) -> None:
        if 0 < number <= len(self._shown):
            shown = self._shown[number - 1]
            again = self.reading is not None and self.reading[0] is shown
            self.close_reasons() if again else self.explain(shown)

    def _read(self, title: str, paragraphs: Iterable[tuple[str, str, str]]) -> None:
        """Open a page of reasons that are about no suggestion: caption, text, where from."""
        self.reading = None, ""
        parts = [f"<p style='font-size: 20pt; font-weight: 700; color: {COLOURS['accent_hover']}'>"
                 f"{escape(title)}</p>"]
        for caption, text, why in paragraphs:
            head = (f"<span style='color: {COLOURS['accent']}; font-weight: 700'>{escape(caption)}"
                    "</span><br>" if caption else "")
            more = (f"<br><span style='color: {COLOURS['muted']}'>{escape(why)}</span>"
                    if why else "")
            parts.append(f"<p style='margin: 10px 0'>{head}{escape(text)}{more}</p>")
        self._write("".join(parts))
        self.enter_button.hide()
        self.fit()

    def explain_style(self) -> None:
        """Why the opponent seems to play like this; the same tap closes it again."""
        guess = self._advice.their_style if self._advice else None
        if guess is None or self.reading == (None, ""):
            self.close_reasons()
            return
        name = self._page._name
        points = [(name(point.hero) if point.hero else "", point.text, point.why)
                  for point in guess.why]
        self._read(guess_text(guess), points or [
            ("", "Nothing more is known about it yet.", "")])

    def explain_plan(self) -> None:
        """What each line of the plan rests on."""
        plan, name = self.plan, self._page._name
        if plan is None:
            return
        habit = "Usual, but no skill asks for it."
        places = [(f"{SPOT_WORDS[spot]}: {name(point.hero)}", point.text,
                   point.why or ("" if point.sure else habit))
                  for spot, point in plan.places if point.text or point.why]
        self._read("Where this comes from", (*places, *(
            (line.caption, line.text, line.why) for line in lines_of_plan(plan))))

    def _write(self, content: str) -> None:
        points = 11 if self.height() < 760 or self.width() < 700 else 13
        self.reader.setHtml(f"<div style='font-size: {points}pt; line-height: 125%'>"
                            f"{content}</div>")

    def explain(self, suggestion: Suggestion, why_not: str = "") -> None:
        page = self._page
        self.reading = suggestion, why_not
        name = page._name(suggestion.hero)
        parts = [f"<p style='font-size: 20pt; font-weight: 700; color: {COLOURS['accent_hover']}'>"
                 f"{escape(name)}</p>"]

        def lines(caption: str, reasons) -> None:
            if reasons:
                parts.append(f"<p style='color: {COLOURS['accent']}; font-weight: 700; "
                             f"margin: 14px 0 2px 0'>{caption}</p>")
            for reason in reasons:
                more = f" <span style='color: {COLOURS['muted']}'>{escape(reason.why)}</span>" if (
                    reason.why) else ""
                parts.append(f"<p style='margin: 4px 0'>{escape(reason.text)}{more}</p>")

        if why_not:
            parts.append(f"<p>{escape(why_not)}</p>")
        elif suggestion.general:
            parts.append("<p>A general choice: nothing is on record for this very draft, so the "
                         "overall results decide.</p>")
        lines("Why", suggestion.reasons)
        lines("Be careful", suggestion.risks)
        if suggestion.built:
            parts.append(f"<p style='margin: 14px 0 4px 0'><span style='color: "
                         f"{COLOURS['accent']}; font-weight: 700'>Usually built</span><br>"
                         f"{escape(suggestion.built)}</p>")
        self._write("".join(parts))
        self.enter_button.setText(f"Enter {name}")
        self.enter_button.setAccessibleName(f"Enter {name}")
        self.enter_button.setVisible(suggestion in self._shown)
        self.fit()

    def close_reasons(self) -> None:
        self.reading = None
        self.fit()
        if self.stage is Stage.CHOOSE:
            self._page.search.setFocus()
        else:
            self.setFocus()

    def take_explained(self) -> None:
        if self.reading is not None and self.reading[0] in self._shown:
            self._page.take_live(self.reading[0].hero, suggested=True)

    # What the player does

    def _take(self, option: Option) -> None:
        self._page.take_live(option.hero_id, suggested=bool(option.number))

    def take_number(self, number: int) -> None:
        if self.advising and number < len(self._shown):
            self._page.enter_suggested(self._shown[number].hero)

    def _say_result(self, result: str | None) -> None:
        self._page._set_result(result)
        if result is not None and not self.card.asks:
            self._page.note.setFocus()  # a few words can be typed at once

    # Own ways, and the questions after the draft

    @property
    def shown_heroes(self) -> list[str]:
        """The suggestions in the order they stand there."""
        return [one.hero for one in self._shown]

    def _open_why(self) -> None:
        """Only by a tap; a second one closes it. It covers the teams, and not the Undo."""
        way = self._page.last_way
        if way is None or self.why_panel.isVisible():
            self.why_panel.hide()
            return
        margins = self._layout.contentsMargins()
        top = self.why_button.geometry().bottom() + 5
        width = self.width() - margins.left() - margins.right()
        ask = why(self._page.draft, way, self._page._name)
        most = self.band.geometry().bottom() - top
        self.why_panel.move(margins.left(), top)
        self.why_panel.open(ask, width, most)
        if top + self.why_panel.height() > self.band.geometry().top() + 4:
            self.why_panel.open(ask, width - self.undo_button.width() - 16, most)

    def _answered_why(self, question: str, reply: Reply) -> None:
        self._page.reply(question, reply)
        self.why_button.hide()

    def _answered(self, question: str, reply: Reply) -> None:
        self._page.reply(question, reply)

    def _enough(self) -> None:
        self._page.stop_asking()
        self.refresh()

    def _heard(self) -> None:
        self.heard()
        self.fit()
        self._page.search.setFocus() if self.stage is Stage.CHOOSE else self.setFocus()

    def _answer_first(self, side: Side) -> None:
        self._page.answer_first(side)

    def _begin_practice(self, side: Side | None) -> None:
        self._page.practice.begin(side)
        self._page._arm(self._page._pressed_at)

    # The Warfare Rule of this match, and all rules in short

    def show_rules(self) -> None:
        dialog = RulesDialog(self._page.warfare_rules(), self)
        dialog.pages.setCurrentIndex(int(self.stage is Stage.RULE))
        dialog.exec()
        dialog.deleteLater()
        self._page.search.setFocus()

    def _choices(self) -> list[tuple[Shown, str]]:
        """The season's rules, and what else the player may see."""
        known = self._page.warfare_rules().rules
        return [(rule.shown, rule.wording) for rule in known] + [
            (NONE_SHOWN, "The game shows no rule, for example because the opponent is below "
                         "Champion"),
            (OTHER, "One that is not in this list")]

    def _offer_rules(self) -> None:
        wanted = [(rule, words) for rule, words in self._choices()]
        if [(button.rule, button.words.text()) for button in self.rules] != wanted:
            for button in self.rules:
                self._rules.removeWidget(button)
                button.hide()
                button.deleteLater()
            self.rules = [RuleButton(rule, words) for rule, words in wanted]
            for button in self.rules:
                button.clicked.connect(lambda _=False, r=button.rule: self._page.answer_rule(r))
        listed = self._page.warfare_rules()
        season = f"Warfare Rules of {listed.season}. " if listed.season else ""
        self.rules_said.setText((season + (listed.doubt or listed.unknown)).strip())

    def _place_rules(self) -> None:
        columns = 2 if self.width() >= 560 else 1
        for place, button in enumerate(self.rules):
            row, column = divmod(place, columns)
            if self._rules.itemAtPosition(row, column) is None or self._rules.itemAtPosition(
                    row, column).widget() is not button:
                self._rules.addWidget(button, row, column)
            button.setFixedHeight(max(button.minimumSizeHint().height(),
                                      min(150, self.height() // 8)))

    def rule_menu(self) -> QMenu:
        menu = QMenu(self)
        for rule, _words in self._choices():
            action = QAction(rule.name, menu, checkable=True,
                             checked=rule == self._page.draft.warfare)
            action.triggered.connect(lambda _=False, r=rule: self._page.answer_rule(r))
            menu.addAction(action)
        return menu

    def _choose_rule(self) -> None:
        menu = self.rule_menu()
        menu.exec(self.rule_button.mapToGlobal(self.rule_button.rect().bottomLeft()))
        menu.deleteLater()

    def _follow(self) -> None:
        advice = self._page.advice
        if advice is not None and advice.nothing is not None and advice.nothing.go is not None:
            self._page._follow(advice.nothing.go)

    def style_menu(self) -> QMenu:
        """One tap opens it, each further one adds a style or takes it away. The suggestions
        follow at once."""
        menu = StyleMenu(self)
        for style, label in STYLE_NAMES.items():
            action = QAction(label, menu, checkable=True,
                             checked=style in self._page.playstyles)
            action.triggered.connect(lambda _=False, s=style: self._page.toggle_playstyle(s))
            menu.addAction(action)
        return menu

    def _choose_style(self) -> None:
        menu = self.style_menu()
        menu.exec(self.style_button.mapToGlobal(self.style_button.rect().bottomLeft()))
        menu.deleteLater()

    def steer(self) -> bool:
        """An arrow key in the empty search field: on to the pictures, if there are any."""
        if (self._page.search.text().strip() or self.board.isHidden()
                or not self.board.options):
            return False
        self.board.step(1)
        return True

    def keyPressEvent(self, event) -> None:
        key = event.key()
        plain = not event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                         | Qt.KeyboardModifier.AltModifier)
        if plain and self.stage is Stage.PRACTICE and key in (
                Qt.Key.Key_M, Qt.Key.Key_O, Qt.Key.Key_C):
            self._begin_practice({Qt.Key.Key_M: MINE, Qt.Key.Key_O: THEIRS}.get(key))
        elif plain and self.stage is Stage.FIRST and key in (Qt.Key.Key_M, Qt.Key.Key_O):
            self._answer_first(MINE if key == Qt.Key.Key_M else THEIRS)
        elif plain and self.stage is Stage.END and key in (Qt.Key.Key_W, Qt.Key.Key_L):
            self._say_result(WON if key == Qt.Key.Key_W else LOST)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            used = QApplication.focusWidget()
            if used is self._page.note:  # written; once more starts the next draft
                self.next_button.setFocus()
            elif isinstance(used, Button) and self.isAncestorOf(used):
                used.click()
        elif key == Qt.Key.Key_Escape and self.reading is not None:
            self.close_reasons()
        elif key == Qt.Key.Key_Escape and self.stage is Stage.CHOOSE:
            self._page.search.setFocus()
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "tappable"):
            self._dress()
