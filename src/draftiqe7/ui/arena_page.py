"""The Arena: who defends, which own four to attack with, and how it went.

One question at a time. The defenders are put at their places first, and the advice
(coach/arena.py) is there from the first of them on. After the battle one tap keeps the result,
with the team really used. Everything is entered by hand and kept apart from the drafts; see
db/arena.py.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import nicknames
from draftiqe7.catalog import fold
from draftiqe7.coach.arena import Arena, ArenaAdvice, ArenaTeam, Own
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.evidence import listed
from draftiqe7.db.arena import MOST_MATCHES, TEAM, ArenaRepository, GuideEntry, TeamRecord
from draftiqe7.db.arena_places import recall, remember
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.state import Side
from draftiqe7.draft.unlisted import PREFIX, name_without_data
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import RosterEntry, eligible_hero_ids
from draftiqe7.ui.arena_parts import (
    SPOTS,
    Advised,
    Area,
    DefenceView,
    HeroPicker,
    Lines,
    Place,
    SoFar,
    TeamView,
)
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.controls import Button, Empty, FadeLabel
from draftiqe7.ui.fight_view import SPOT_WORDS
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import GAP, LARGE_TEXT, is_large, retidy, title_font
from draftiqe7.ui.welcome import scrolled

log = logging.getLogger("draftiqe7")

GUIDE = "What does the game's Attack Guide say?"
MY_DEFENCE = "My Defense Team"
STRONGER = "Dangerous on Auto: gets stronger when hit"
AUTO = "The Arena is fought on Auto, so this team is chosen for that."
_SIDE_BY_SIDE = 860  # from this width on the advice stands beside what is entered
_LEAST_WORDS = 140  # height of the advice below the teams; in a lower window the page scrolls
_MOST_NAMED = 3  # heroes who answer a danger
_LARGE = "FadeLabel#title { font-size: 26pt; }"


class What(Enum):
    """Which places a hero is being chosen for."""

    DEFENDER = "defender"
    ATTACKER = "attacker"  # of the own team really used
    GUIDE = "guide"
    OWN_DEFENCE = "own defense"


@dataclass(frozen=True)
class Fight:
    """What the player has said about one battle. Undo goes back from one to the one before."""

    places: tuple[str | None, ...] = (None,) * TEAM  # the defenders: Front, Top, Bottom, Back
    placed: bool = False  # by hand at least once, not only typed one after the other
    recalled: bool = False  # they stand as they did last time
    shown: int = 0  # which of the suggested teams
    team: tuple[str | None, ...] = ()  # the player's own choice; empty: the suggested one
    kept: int | None = None  # the number of the stored battle
    won: bool = False

    @property
    def defence(self) -> tuple[str, ...]:
        """Who is known of the defenders, wherever they stand."""
        return tuple(hero for hero in self.places if hero is not None)

    @property
    def free(self) -> int | None:
        """The first empty place, where the next hero goes who is only typed."""
        return next((n for n, hero in enumerate(self.places) if hero is None), None)


def _panel() -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame(objectName="panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(16, 12, 16, 14)
    layout.setSpacing(8)
    return panel, layout


def _number(name: str, most: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(0, most)
    box.setAccessibleName(name)
    box.setMinimumSize(74, 34)
    return box


class ArenaPage(QWidget):
    """`coach` gives the coach of now: its skill texts and roles, never its statistics."""

    roster_wanted = Signal()

    def __init__(self, profiles: ProfileRepository, arena: ArenaRepository,
                 settings: AppSettings, catalog: HeroCatalog, pictures: HeroPictures,
                 art: ArtLoader, coach: Callable[[], Coach]) -> None:
        super().__init__()
        self._profiles, self._store, self._settings = profiles, arena, settings
        self._pictures, self._coach = pictures, coach
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._advisor: Arena | None = None
        self._profile_id: int | None = None
        self.today = date.today  # tests give another one
        self._roster: dict[str, RosterEntry] = {}
        self._pool: frozenset[str] = frozenset()
        self._styles: frozenset = frozenset()
        self._own_defence: tuple[str | None, ...] = (None,) * TEAM

        self.fight = Fight()
        self._back: list[Fight] = []
        self.asking: tuple[What, int] | None = (What.DEFENDER, 0)
        self.hand = ""  # a hero whose place is asked for
        self._lifted = -1  # the place it was taken up from; -1: from the list
        self._aimed = False  # a place was tapped first, so the next hero goes there at once
        self.at_home = False  # the own Defense Team is on the page instead of a battle
        self._drafts: tuple[ArenaTeam, ...] = ()  # suggested Defense Teams, while one is shown
        self._draft = 0
        self._records: tuple[TeamRecord, ...] = ()
        self._guide: tuple[GuideEntry, ...] = ()
        self._typed: tuple[str | None, ...] = (None,) * TEAM  # for the Attack Guide
        self._advice: ArenaAdvice | None = None
        self._ask = QTimer(self, singleShot=True, interval=15)  # after the hero is drawn
        self._ask.timeout.connect(self._show_advice)
        self._large = False
        self._unasked = True  # the list of heroes is not filled before the page is seen

        self._build(catalog, art)
        self.setAccessibleName("Arena")

    # Its parts

    def _build(self, catalog: HeroCatalog, art: ArtLoader) -> None:
        self.title = FadeLabel(20, objectName="title")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.undo_button = Button(icon("undo"), "Undo")
        self.undo_button.clicked.connect(self.undo)
        self.other_button = Button("Another defense")
        self.other_button.clicked.connect(self.next_defence)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self.title, 1)
        head.addWidget(self.undo_button)
        head.addWidget(self.other_button)
        self.sentence = wrapped(name="muted")

        content = QWidget()
        self.defence_view = DefenceView(self._pictures, art, content)
        self.defence_view.tapped.connect(self._spot_tapped)
        self.defence_view.typed.connect(self._type)
        self.defence_view.left.connect(self._put_back)
        self.picker = HeroPicker(catalog, self._pictures)
        self.picker.chosen.connect(self._chosen)
        self.picker.held.connect(self._take_in_hand)
        self.picker.left.connect(self._leave_question)

        self.team_view = TeamView(self._pictures, art, content)
        self.team_view.tapped.connect(self._tapped)
        self.so_far = SoFar(self._pictures)
        words = QWidget()
        self._words = QVBoxLayout(words)
        self._words.setContentsMargins(0, 0, 0, 0)
        self._words.setSpacing(10)
        self.lines = Lines(self._pictures)
        self.roster_button = Button("Go to Heroes")
        self.roster_button.clicked.connect(self.roster_wanted)
        self._words.addWidget(self.lines)
        self._words.addWidget(self.roster_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.before, self._before = _panel()
        self._words.addWidget(self.before)
        self._words.addWidget(self._guide_part())
        self.home_words = wrapped(name="muted")  # the weeks of the own Defense Team
        self._words.addWidget(self.home_words)
        self._words.addStretch(1)
        self.body: QScrollArea = scrolled(words)
        self.body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.week = self._week_part()
        self._grid = QGridLayout(content)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(GAP + 4)
        self._grid.setVerticalSpacing(8)
        self._columns = 0
        self._set_columns(1)  # a part shown before it has its place would be a window of its own
        self.area = Area(content)

        self.more_button = Button()
        self.more_button.clicked.connect(self._another_team)
        self.won_button = Button(icon("done"), "Won")
        self.lost_button = Button(icon("close"), "Lost")
        for button, won in ((self.won_button, True), (self.lost_button, False)):
            button.setMinimumSize(104, 46)
            button.clicked.connect(lambda _=False, w=won: self._keep(w))
        self.next_button = Button("Next defense", objectName="primary")
        self.next_button.setMinimumHeight(46)
        self.next_button.clicked.connect(self.next_defence)
        self.home_back = Button(icon("undo"), "Back")
        self.home_back.setMinimumHeight(46)
        self.home_back.clicked.connect(self._leave_home)
        self.suggest_button = Button(icon("shield"), "Suggest a defense", objectName="primary")
        self.suggest_button.clicked.connect(self._suggest_defence)
        self.take_button = Button(icon("done"), "Use this team", objectName="primary")
        self.take_button.clicked.connect(self._take_defence)
        for button in (self.suggest_button, self.take_button):
            button.setMinimumHeight(46)
        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(8)
        foot.addWidget(self.home_back)
        foot.addWidget(self.more_button)
        foot.addStretch(1)
        for button in (self.won_button, self.lost_button, self.next_button,
                       self.suggest_button, self.take_button):
            foot.addWidget(button)

        self.empty = Empty("swords")
        self.empty.say("No hero data yet", "Collect it in Settings. Then the Arena begins here.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 6)
        layout.setSpacing(8)
        layout.addWidget(self.empty, 1)
        layout.addLayout(head)
        layout.addWidget(self.sentence)
        layout.addWidget(self.area, 1)
        layout.addWidget(self.foot)

    def _guide_part(self) -> QWidget:
        """What the player reads in the game and enters. Small, and closed until asked for."""
        self.guide_part = QWidget()
        outer = QVBoxLayout(self.guide_part)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.guide_rows = QVBoxLayout()
        self.guide_rows.setSpacing(6)
        outer.addLayout(self.guide_rows)
        self.guide_button = Button(GUIDE, checkable=True)
        self.guide_button.toggled.connect(lambda _: self._render())
        outer.addWidget(self.guide_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.guide_form, inside = _panel()
        inside.addWidget(wrapped("Enter one team as the game shows it. It stays your entry, "
                                 "with its date.", "muted"))
        self.attackers = [Place(Side.MINE, n, self._pictures) for n in range(TEAM)]
        row = QHBoxLayout()
        row.setSpacing(6)
        for number, place in enumerate(self.attackers):
            place.setFixedHeight(56)
            place.clicked.connect(lambda _=False, n=number: self._ask_for(What.GUIDE, n))
            row.addWidget(place, 1)
        inside.addLayout(row)
        self.win_rate = QDoubleSpinBox()
        self.win_rate.setRange(0, 100)
        self.win_rate.setDecimals(1)
        self.win_rate.setSuffix(" %")
        self.win_rate.setAccessibleName("Win rate in the Attack Guide, in percent")
        self.win_rate.setMinimumSize(96, 34)
        self.matches = _number("Number of matches in the Attack Guide", MOST_MATCHES)
        self.matches.setMinimumWidth(110)
        self.guide_keep = Button("Keep")
        self.guide_keep.clicked.connect(self._enter_guide)
        inside.addWidget(row_of(QLabel("Win rate"), self.win_rate,
                                QLabel("Matches"), self.matches, self.guide_keep))
        outer.addWidget(self.guide_form)
        for box in (self.win_rate, self.matches):
            box.valueChanged.connect(lambda _: self._show_guide_form())
        return self.guide_part

    def _week_part(self) -> QWidget:
        """Once a week, while nothing else is going on: how the own defence did."""
        week, layout = _panel()
        self.week_said = wrapped()
        layout.addWidget(self.week_said)
        self.week_won, self.week_lost = (_number(f"Battles your Defense Team {what} this week",
                                                 9999) for what in ("won", "lost"))
        self.week_keep, self.week_leave = Button("Keep"), Button("Not this week")
        self.week_keep.clicked.connect(lambda: self._say_week(
            self.week_won.value(), self.week_lost.value()))
        self.week_leave.clicked.connect(lambda: self._say_week(None, None))
        fields = (QLabel("Won"), self.week_won, QLabel("Lost"), self.week_lost, self.week_keep)
        self.week_form = (*fields, self.week_leave)
        self.week_change = Button()
        self.week_change.clicked.connect(lambda: self._change_week())
        self.home_button = Button(icon("shield"), MY_DEFENCE)
        self.home_button.clicked.connect(lambda: self._show_home(True))
        layout.addWidget(row_of(*self.week_form, self.week_change, self.home_button))
        self._changing_week = False
        return week

    # Who is who

    def _name(self, hero: str | None) -> str:
        if hero is None:
            return ""
        return self._heroes[hero].name if hero in self._heroes else name_without_data(hero)

    def _names(self, heroes) -> str:
        return listed(self._name(hero) for hero in heroes)

    # The advice

    @property
    def advice(self) -> ArenaAdvice:
        """About the defence as it is now."""
        if self._ask.isActive() or self._advice is None:
            self._ask.stop()
            self._show_advice()
        return self._advice

    @property
    def _arena(self) -> Arena:
        coach = self._coach()
        if self._advisor is None or self._advisor.roles is not coach.roles:
            self._advisor = Arena.of(coach)
        return self._advisor

    @property
    def _own(self) -> tuple[Own, ...]:
        return tuple(Own(one.team, one.won, one.lost) for one in self._records)

    def _think(self) -> None:
        """Read what is stored about this defence and ask the coach, once the page has drawn
        the hero just entered."""
        self._advice = None
        self._ask.start()
        self._render()

    def _show_advice(self) -> None:
        self._read_records()
        self._advice = self._arena.advise(self.fight.places, self._pool, self._styles,
                                          self._own)
        self._render()

    def _read_records(self) -> None:
        self._records, self._guide = (), ()
        if self._profile_id is None or len(self.fight.defence) < TEAM:
            return
        try:
            self._records = self._store.against(self._profile_id, self.fight.defence)
            self._guide = self._store.guide(self._profile_id, self.fight.defence)
        except sqlite3.Error:
            log.warning("The Arena results could not be read", exc_info=True)

    def current(self) -> ArenaTeam | None:
        """The team on the page: the player's own choice, or the suggested one."""
        fight, advice = self.fight, self._advice
        if fight.team:
            whole = None not in fight.team
            return self._arena.judge(fight.team, fight.places, self._own) if whole else None
        if advice is None or not advice.teams:
            return None
        return advice.teams[min(fight.shown, len(advice.teams) - 1)]

    def _at_places(self) -> tuple[str | None, ...]:
        """The heroes on the page: Front, Top, Bottom, Back."""
        team = self.current()
        if team is None:
            return self.fight.team or (None,) * TEAM
        at = {spot: point.hero for spot, point in team.places}
        return tuple(at.get(spot) for spot in SPOTS)

    # What the player does

    def _change(self, fight: Fight, asking: tuple[What, int] | None = None) -> None:
        self._back.append(self.fight)
        self.fight, self.asking = fight, asking
        self._think()

    def undo(self) -> None:
        if self.hand:
            self._put_back()
            return
        if not self._back:
            return
        before = self._back[-1]
        if self.fight.kept is not None and before.kept is None and not save(
                self, lambda: self._store.remove(self._profile_id, self.fight.kept)):
            return
        self._back.pop()
        self.fight = before
        self._empty_hand()
        self.asking = self._next_defender()
        self._think()
        self._ask_picker()

    def _next_defender(self) -> tuple[What, int] | None:
        free = self.fight.free
        return None if free is None else (What.DEFENDER, free)

    def _empty_hand(self) -> None:
        self.hand, self._lifted, self._aimed = "", -1, False

    # The defenders at their places

    def _take_in_hand(self, hero: str) -> None:
        """Tapped in the list. A second tap puts it back."""
        if self.asking is None or self.asking[0] is not What.DEFENDER:
            return
        if self._lifted >= 0 or self._aimed:  # who stands at that place is the question
            self._chosen(hero)
            return
        self.hand = "" if hero == self.hand else hero
        self.picker.hold(self.hand)
        self._render()
        if self.hand:
            self.defence_view.seats[self.asking[1]].setFocus()

    def _spot_tapped(self, place: int) -> None:
        there = self.fight.places[place]
        if self.hand and self._lifted < 0:
            self._put(self.hand, place)
        elif self.hand and place == self._lifted:
            self._put_back()
        elif self.hand:
            places = list(self.fight.places)
            places[place], places[self._lifted] = self.hand, there
            self._place(tuple(places))
        elif there is not None:
            self.hand, self._lifted, self.asking = there, place, (What.DEFENDER, place)
            self._render()
            self._ask_picker(keys=False)  # by keyboard, another place is asked for first
        else:
            self._aimed, self.asking = True, (What.DEFENDER, place)
            self._render()
            self._ask_picker()

    def _put(self, hero: str, place: int, by_hand: bool = True) -> None:
        places = list(self.fight.places)
        places[place] = hero
        self._place(tuple(places), by_hand)

    def _place(self, places: tuple[str | None, ...], by_hand: bool = True) -> None:
        """Four who were only typed stand where they stood last time, if that is known."""
        self._empty_hand()
        fight = replace(self.fight, places=places, shown=0, recalled=False,
                        placed=self.fight.placed or by_hand)
        if fight.free is None and not fight.placed and (last := self._last_time(fight)):
            fight = replace(fight, places=last, recalled=True)
        self._change(fight)
        self.asking = self._next_defender()
        self._render()
        self._ask_picker()

    def _last_time(self, fight: Fight) -> tuple[str, ...] | None:
        try:
            return recall(self._settings, self._profile_id, fight.defence)
        except sqlite3.Error:
            log.warning("The places of the defenders could not be read", exc_info=True)
            return None

    def _put_back(self) -> None:
        self._empty_hand()
        self._leave_question()

    def _type(self, letter: str) -> None:
        """Typed while a place has the keys: it is meant for the search."""
        if not self.picker.isHidden():
            self.picker.search.setFocus()
            self.picker.search.insert(letter)

    def next_defence(self) -> None:
        self.fight, self._back = Fight(), []
        self._empty_hand()
        self._typed = (None,) * TEAM
        self.guide_button.setChecked(False)
        self.win_rate.setValue(0)
        self.matches.setValue(0)
        self.asking = (What.DEFENDER, 0)
        self.body.verticalScrollBar().setValue(0)
        self._think()
        self._ask_picker()

    def _ask_for(self, what: What, place: int) -> None:
        self._empty_hand()
        self.asking = what, place
        self._render()
        self._ask_picker()

    def _tapped(self, place: int) -> None:
        if self._drafts:
            return  # a suggestion is taken first, then changed
        self._ask_for(What.OWN_DEFENCE if self.at_home else What.ATTACKER, place)

    def _leave_question(self) -> None:
        self._empty_hand()
        self.asking = None if self.at_home else self._next_defender()
        self._render()
        self._ask_picker()

    def _ask_picker(self, keys: bool = True) -> None:
        """Put the open question into the list of heroes. `keys`: and take the keyboard."""
        self._unasked = not self.isVisible()
        if self._unasked or self._profile_id is None or not self._heroes:
            return
        if self.asking is None:
            self.body.setFocus()  # the arrow keys scroll, and Enter keeps no result by accident
            return
        what, place = self.asking
        owned = sorted(self._roster, key=lambda hero: (hero not in self._pool, self._name(hero)))
        try:
            met = self._store.seen(self._profile_id)
        except sqlite3.Error:
            log.warning("The defenders met before could not be read", exc_info=True)
            met = ()
        if what is What.DEFENDER:
            old = self.fight.places[place]
            self.picker.ask(f"Who is it instead of {self._name(old)}?" if old else
                            f"Who stands at the place {SPOT_WORDS[SPOTS[place]]}?"
                            if self._aimed else "", first=met, taken=self.fight.defence,
                            new=True, back=old is not None or self._aimed, hands=True,
                            met=[hero for hero in met if hero.startswith(PREFIX)])
        else:
            team = {What.ATTACKER: self._at_places(), What.GUIDE: self._typed,
                    What.OWN_DEFENCE: self._own_defence}[what]
            old = team[place]
            where = SPOT_WORDS[SPOTS[place]]
            self.picker.ask({
                What.ATTACKER: f"Whom did you use instead of {self._name(old)}?" if old else
                "Whom did you use?",
                What.GUIDE: f"Attacker {place + 1} in the Attack Guide",
                What.OWN_DEFENCE: f"Who stands at the place {where}?"}[what],
                first=owned, taken=filter(None, team), back=True)
        if keys:
            self.picker.search.setFocus()

    def _chosen(self, hero: str) -> None:
        """The answer to the open question. A defender who is typed goes to the next free
        place, or to the one that was tapped."""
        if self.asking is None:
            return
        (what, place), fight = self.asking, self.fight

        def put(team: tuple[str | None, ...]) -> tuple[str | None, ...]:
            return (*team[:place], hero, *team[place + 1:])

        if what is What.DEFENDER:
            self._put(hero, place, by_hand=self._aimed)
            return
        elif what is What.ATTACKER:
            team = put(self._at_places())
            empty = next((n for n, one in enumerate(team) if one is None), None)
            self._change(replace(fight, team=team),
                         self._next_defender() if empty is None else (What.ATTACKER, empty))
        elif what is What.GUIDE:
            self._typed = put(self._typed)
            empty = next((n for n, one in enumerate(self._typed) if one is None), None)
            self.asking = None if empty is None else (What.GUIDE, empty)
            self._render()
        else:
            team = put(self._own_defence)
            if save(self, lambda: self._store.set_defence(self._profile_id, team)):
                self._own_defence = team
            empty = next((n for n, one in enumerate(self._own_defence) if one is None), None)
            self.asking = None if empty is None else (What.OWN_DEFENCE, empty)
            self._render()
        self._ask_picker()

    def _another_team(self) -> None:
        """The next suggestion, or back from the player's own choice to the first one."""
        if self.at_home:
            self._draft = (self._draft + 1) % max(1, len(self._drafts))
            self._render()
            return
        teams = len(self.advice.teams)
        self.fight = (replace(self.fight, team=(), shown=0) if self.fight.team else
                      replace(self.fight, shown=(self.fight.shown + 1) % max(1, teams)))
        self._render()

    def _use(self, team: tuple[str, ...]) -> None:
        self._change(replace(self.fight, team=team))
        self.body.verticalScrollBar().setValue(0)

    def _keep(self, won: bool) -> None:
        team = self._at_places()
        if None in team or len(self.fight.defence) < TEAM or self.fight.kept is not None:
            return
        kept: list[int] = []
        if save(self, lambda: kept.append(self._store.add(
                self._profile_id, self.fight.defence, team, won))):
            # The team stays the one it is, also where the result changes the suggestions.
            if self.fight.placed:
                save_quietly(lambda: remember(self._settings, self._profile_id,
                                              self.fight.places))
            self._change(replace(self.fight, team=team, kept=kept[0], won=won))
            self.next_button.setFocus()

    def _forget(self, record: TeamRecord) -> None:
        result = "won" if record.newest_won else "lost"
        if QMessageBox.question(
                self, "Arena", f"Delete the last result with {self._names(record.team)} against "
                f"this defense ({result}, {record.last})?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            save(self, lambda: self._store.remove(self._profile_id, record.newest))
            self._think()

    # The Attack Guide

    def _enter_guide(self) -> None:
        if save(self, lambda: self._store.enter_guide(
                self._profile_id, self.fight.defence, self._typed, self.win_rate.value(),
                self.matches.value(), self.today())):
            self._typed = (None,) * TEAM
            self.win_rate.setValue(0)
            self.matches.setValue(0)
            self.guide_button.setChecked(False)
            self._think()

    def _forget_guide(self, entry: GuideEntry) -> None:
        save(self, lambda: self._store.remove_guide(self._profile_id, entry.id))
        self._think()

    # The own defence

    def _show_home(self, on: bool) -> None:
        self._empty_hand()
        self.at_home, self._drafts = on, ()
        self.asking = None if on else self._next_defender()
        self._render()
        self._ask_picker()

    def _leave_home(self) -> None:
        """From a suggestion back to the own team, from there back to the battles."""
        self._show_home(bool(self._drafts))

    def _suggest_defence(self) -> None:
        self._drafts, self._draft = self._arena.defend(self._pool, self._styles), 0
        self._render()

    def _take_defence(self) -> None:
        """Only now it takes the place of the one that was kept."""
        at = {spot: point.hero for spot, point in self._drafts[self._draft].places}
        team = tuple(at[spot] for spot in SPOTS)
        if save(self, lambda: self._store.set_defence(self._profile_id, team)):
            self._own_defence, self._drafts = team, ()
        self._render()

    def _say_week(self, won: int | None, lost: int | None) -> None:
        if save(self, lambda: self._store.set_week(self._profile_id, self.today(), won, lost)):
            self._changing_week = False
        self._render()

    def _change_week(self) -> None:
        self._changing_week = True
        self._render()
        self.week_won.setFocus()

    # Showing it

    def _render(self) -> None:
        if self._profile_id is None:
            return
        ready, home, fight = bool(self._heroes), self.at_home, self.fight
        what = self.asking[0] if self.asking else None
        whole = len(fight.defence) == TEAM
        # While a hero of the own team is looked for, that is the only question.
        alone = what in (What.ATTACKER, What.GUIDE, What.OWN_DEFENCE)
        start = not fight.defence and not home
        defending = what is What.DEFENDER
        self.empty.setVisible(not ready)
        for part, shown in (
                (self.title, True), (self.undo_button, not home),
                (self.other_button, bool(fight.defence) and not home and fight.kept is None),
                (self.area, True), (self.defence_view, not home),
                (self.picker, what is not None), (self.week, start),
                (self.team_view, home and not alone or whole and what is None),
                (self.so_far, defending and not start), (self.body, not alone and not start),
                (self.foot, home and not alone or whole and what is None)):
            part.setVisible(ready and shown)
        self.sentence.setVisible(ready and not alone)
        if not ready:
            return
        self.undo_button.setEnabled(bool(self._back or self.hand))
        self.title.setText(self._title())
        self.sentence.setText(self._sentence())
        self.defence_view.show_defence(
            ((self._heroes.get(hero), self._name(hero)) for hero in fight.places),
            hand=self._name(self.hand or None), lifted=self._lifted,
            due=self.asking[1] if defending and not self.hand else -1,
            usable=fight.kept is None)
        if start:
            self._show_week()
        elif home:
            self._show_defence()
        else:
            self._show_team()
        self._shape()

    def _title(self) -> str:
        fight = self.fight
        if self.at_home:
            return "Defend with these four" if self._drafts else MY_DEFENCE
        if fight.kept is not None:
            return "Won" if fight.won else "Lost"
        if self.hand:
            return f"Where does {self._name(self.hand)} stand?"
        entered = len(fight.defence)
        return ("Who defends?" if not entered else "Who else defends?" if entered < TEAM else
                "Your team" if fight.team else "Attack with these four"
                if self._advice is None or self._advice.teams else "Whom do you use?")

    def _sentence(self) -> str:
        fight = self.fight
        if self.at_home:
            if self._drafts:
                return ("By skills and elements, not by results. Your own team stays until you "
                        "take it.")
            if len(self._pool) < TEAM:
                return ("Tap a place to choose who stands there. A suggestion needs four Ready "
                        "heroes.")
            return "Tap a place to choose who stands there. It is kept at once."
        if fight.kept is not None:
            return "The result is kept."
        if self._lifted >= 0:
            return "Tap the place, or choose who stands here instead."
        if self.hand:
            return "Tap the place. A second tap on the hero puts it back."
        if len(fight.defence) < TEAM:
            return "Tap a hero, then the place where it stands. Or type the name and press Enter."
        if self._advice is not None and not self._advice.teams and not fight.team:
            return "Tap each place to choose a hero."
        return (AUTO + (" The defenders stand as last time." if fight.recalled else "")
                + " Tap a hero to exchange or move it.")

    def _show_team(self) -> None:
        fight, advice = self.fight, self._advice
        for part in (self.home_words, self.home_back, self.suggest_button, self.take_button):
            part.hide()
        self.before.setVisible(False)
        whole = len(fight.defence) == TEAM
        self.guide_part.setVisible(whole)
        for button in (self.won_button, self.lost_button):
            button.setVisible(whole and fight.kept is None)
            button.setEnabled(advice is not None and None not in self._at_places())
        self.next_button.setVisible(fight.kept is not None)
        if advice is None:  # it follows at once; what is there stays until then
            return
        team, at = self.current(), self._at_places()
        why = {member.hero: member.why for member in team.members} if team else {}
        shown = [(self._heroes.get(hero), self._name(hero),
                  (why.get(hero) or ("Completes the team",))[0] if hero and team else "")
                 for hero in at]
        self.so_far.show_team(shown)
        self.team_view.show_team(
            shown, "" if fight.kept is not None else "Tap to exchange this hero")
        self.lines.show_lines(self._lines(advice, team))
        few = not advice.teams and not fight.team
        self.roster_button.setVisible(few)
        teams = len(advice.teams)
        self.more_button.setVisible(fight.kept is None and (
            bool(fight.team) and bool(teams) or teams > 1))
        self.more_button.setText("Back to the suggestion" if fight.team else
                                 f"Another team ({min(fight.shown, teams - 1) + 1} of {teams})")
        self._show_before(team)
        self._show_guide()

    def _lines(self, advice: ArenaAdvice, team: ArenaTeam | None):
        """What to know about this battle, the most important first."""
        fight = self.fight
        members = [member.hero for member in team.members] if team else []

        def line(caption: str, emblem: str, tone: str, text: str, why: str, hero: str = "",
                 side: Side | None = None):
            return (Advised(caption, emblem, tone, text, hero, why), self._heroes.get(hero),
                    self._name(hero) if hero else "", side)

        if not advice.teams and not fight.team:
            have = len(self._pool)
            yield line("No team yet", "report", "accent_hover", f"{advice.nothing} You have "
                       f"{have or 'none'}. Tap a place to say whom you use.",
                       "Only heroes marked Ready under Heroes are suggested, and Built "
                       "ones if you allow it there.")
        if team is not None and team.own is not None:
            last = next(one.last for one in self._records if set(one.team) == set(members))
            yield line("Your own battles", "history", "accent_hover", team.own.said,
                       f"Counted from what you entered here, last on {last[:10]}. The heroes of "
                       "the defense may have other gear now.")
        if team is not None and team.first is not None:
            caption, emblem, tone = (
                ("Bait", "shield", "accent_hover") if team.bait else
                ("Careful", "ban", "danger") if team.alone else
                ("Hit first", "target", "opponent"))
            yield line(caption, emblem, tone, team.first.text, team.first.why, team.first.hero,
                       Side.MINE)
        now = dict(self._arena.answered(fight.defence, members))
        for text, able in advice.dangers:
            here = now.get(text, ())
            others = [hero for hero in able if hero not in here]
            named = [f"{self._names(here)} in this team"] if here else []
            if others and not here:
                more = len(others) - _MOST_NAMED
                named = [self._names(others[:_MOST_NAMED])
                         + (f" and {more} more" if more > 0 else "") + ", not in this team"]
            answer = f"Answer: {named[0]}." if named else (
                "None of your Ready heroes has an answer.")
            yield line("Danger", "report", "danger", f"{text} {answer}",
                       "From the skill texts in the hero data. An answer is a skill that forbids "
                       "or takes away exactly this. Whether it comes in time is not said.")
        for caption, points in ((STRONGER, advice.stronger),
                                ("Hard to bring down", advice.tough)):
            for point in points:
                yield line(caption, "bolt", "opponent", point.text, f"{point.why} Nobody aims "
                           "on Auto, so it cannot be left alone.", point.hero, Side.THEIRS)
        if team is not None and team.target is not None:
            yield line("Your first target", "target", "accent_hover", team.target.text,
                       team.target.why, team.target.hero, Side.THEIRS)
        if team is not None and team.lacks:
            yield line("Careful", "ban", "danger", f"Nobody in this team brings "
                       f"{' or '.join(team.lacks)}.", "By the roles read from the skill texts "
                       "and base stats.")
        yield from self._place_lines(advice.places, Side.THEIRS)
        if team is not None:
            yield from self._place_lines(team.places, Side.MINE)
        for hero in fight.defence:
            if hero not in self._heroes:
                yield line("Not in your hero data", "question", "muted", "Nothing is known about "
                           f"{self._name(hero)}, so nothing is said about this hero.",
                           "New heroes come with the next update of the hero data.")

    def _place_lines(self, places, side: Side):
        """Only what a skill says about a place, no habits."""
        caption, tone = (("Place", "accent_hover") if side is Side.MINE else
                         ("Their place", "opponent"))
        for spot, point in places:
            if point.sure:
                yield (Advised(caption, "paths", tone, f"{SPOT_WORDS[spot]}, "
                               f"{self._name(point.hero)}: {point.text}.", point.hero, point.why),
                       self._heroes.get(point.hero), self._name(point.hero), side)

    def _show_before(self, team: ArenaTeam | None) -> None:
        """The other teams the player has used here. Those that only lost stand here too."""
        _clear(self._before)
        shown = {member.hero for member in team.members} if team else set()
        only = len(self._records) == 1 and set(self._records[0].team) == shown
        if not self._records or only and self.fight.kept is not None:
            return  # the line about the own battles has said it
        self._before.addWidget(QLabel("AGAINST THIS DEFENSE BEFORE", objectName="caption"))
        for one in self._records:
            said = f"{self._names(one.team)}: {one.won} won, {one.lost} lost"
            use = Button("Use this team")
            use.setAccessibleName(f"Use this team: {self._names(one.team)}")
            use.clicked.connect(lambda _=False, team=one.team: self._use(team))
            drop = Button(icon("delete"), "", objectName="tool")
            drop.setToolTip("Delete the last result with this team")
            drop.setAccessibleName(f"Delete the last result with {self._names(one.team)}")
            drop.clicked.connect(lambda _=False, record=one: self._forget(record))
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(wrapped(said), 1)
            if self.fight.kept is None:
                if set(one.team) != shown:
                    row.addWidget(use)
                row.addWidget(drop)
            self._before.addLayout(row)
        self.before.setVisible(True)
        retidy(self.before)

    def _show_guide(self) -> None:
        _clear(self.guide_rows)
        free = self.fight.kept is None
        for entry in self._guide:
            panel, inside = _panel()
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(wrapped(self._names(entry.team)), 1)
            use = Button("Use this team")
            use.setAccessibleName(f"Use this team: {self._names(entry.team)}")
            use.clicked.connect(lambda _=False, team=entry.team: self._use(team))
            drop = Button(icon("delete"), "", objectName="tool")
            drop.setToolTip("Delete this entry")
            drop.setAccessibleName(f"Delete the entry about {self._names(entry.team)}")
            drop.clicked.connect(lambda _=False, one=entry: self._forget_guide(one))
            if free:
                row.addWidget(use)
                row.addWidget(drop)
            inside.addLayout(row)
            inside.addWidget(wrapped(
                f"{entry.win_rate:.1f}% of {entry.matches:,} matches, by the Attack Guide, "
                f"entered on {entry.entered}", "muted"))
            self.guide_rows.addWidget(panel)
        retidy(self.guide_part)
        self.guide_button.setVisible(free)
        self._show_guide_form()

    def _show_guide_form(self) -> None:
        self.guide_form.setVisible(self.guide_button.isChecked() and self.fight.kept is None)
        for place, hero in zip(self.attackers, self._typed, strict=True):
            place.show_hero(self._heroes.get(hero), self._name(hero), due=False, empty=True)
        self.guide_keep.setEnabled(None not in self._typed and self.matches.value() > 0)

    def _show_week(self) -> None:
        try:
            week = self._store.week(self._profile_id, self.today())
            attacks = self._store.attacks(self._profile_id, self.today())
        except sqlite3.Error:
            log.warning("The week in the Arena could not be read", exc_info=True)
            self.week.hide()
            return
        asked = week is None or self._changing_week
        for part in self.week_form:
            part.setVisible(asked)
        self.week_change.setVisible(not asked)
        self.week_leave.setVisible(asked and week is None)
        if asked:
            self.week_said.setText("How many battles did your Defense Team win and lose this "
                                   "week?")
            for box, value in ((self.week_won, week and week.won),
                               (self.week_lost, week and week.lost)):
                if not box.hasFocus():
                    box.setValue(value or 0)
            return
        said = [f"Defense this week: {week.won} won, {week.lost} lost."
                if week.won is not None else "Defense this week: not entered."]
        if any(attacks):
            said.append(f"Offense, entered here: {attacks[0]} won, {attacks[1]} lost.")
        self.week_said.setText(" ".join(said))
        self.week_change.setText("Change" if week.won is not None else "Enter it")

    def _show_defence(self) -> None:
        for part in (self.before, self.guide_part, self.roster_button, self.more_button,
                     self.won_button, self.lost_button, self.next_button):
            part.hide()
        self.lines.show_lines(())
        self.home_back.show()
        drafts, own = self._drafts, self._own_defence
        self.suggest_button.setVisible(not drafts and len(self._pool) >= TEAM)
        self.take_button.setVisible(bool(drafts))
        self.more_button.setVisible(len(drafts) > 1)
        self.more_button.setText(f"Another team ({self._draft + 1} of {len(drafts)})")
        team = drafts[self._draft] if drafts else (
            self._arena.guard(own) if all(hero in self._heroes for hero in own) else None)
        if drafts:
            at = {spot: point.hero for spot, point in team.places}
            own = tuple(at[spot] for spot in SPOTS)
        why = {member.hero: member.why for member in team.members} if team else {}
        self.team_view.show_team(
            ((self._heroes.get(hero), self._name(hero), (why.get(hero) or ("",))[0])
             for hero in own), "" if drafts else "Tap to choose another hero")
        try:
            weeks = self._store.weeks(self._profile_id)
        except sqlite3.Error:
            weeks = ()
        won, lost = sum(week.won for week in weeks), sum(week.lost for week in weeks)
        lines = [f"Week of {week.monday}: {week.won} won, {week.lost} lost" for week in weeks[:8]]
        if len(weeks) > 1:
            lines.insert(0, f"All {len(weeks)} weeks you entered: {won} won, {lost} lost\n")
        self.home_words.setText("\n".join(lines) or "Once a week this page asks how many battles "
                                "it won and lost. Your answers stand here.")
        self.home_words.setVisible(not drafts)
        if team is not None:
            first = team.first
            self.lines.show_lines((
                (Advised("Careful" if team.alone else "Hit first", "ban" if team.alone else
                         "target", "danger" if team.alone else "accent_hover", first.text,
                         first.hero, first.why), self._heroes.get(first.hero),
                 self._name(first.hero), Side.MINE),
                *self._place_lines(team.places, Side.MINE)))

    # For a profile

    def load(self, profile_id: int):
        profile = self._profiles.get(profile_id)
        return (self._profiles.roster(profile_id), profile.include_built,
                self._profiles.playstyles(profile_id), self._store.defence(profile_id),
                {fold(name): hero for name, hero in nicknames.load(
                    self._settings, profile_id).items()})

    def show_profile(self, profile_id: int, loaded=None) -> None:
        other = profile_id != self._profile_id
        roster, include_built, styles, self._own_defence, self.picker.nicknames = (
            loaded or self.load(profile_id))
        pool = eligible_hero_ids(roster, self._heroes, include_built=include_built)
        same = not other and (pool, styles) == (self._pool, self._styles)
        self._profile_id, self._roster = profile_id, roster
        self._pool, self._styles = pool, styles
        if other:
            self.at_home, self._drafts, self._changing_week = False, (), False
            self.next_defence()
        elif not same or self._advisor is None or self._advisor.roles is not self._coach().roles:
            self._think()
        else:
            self._render()

    def refresh(self) -> None:
        """What was changed on other pages: the roster, the playstyle, a nickname."""
        if self._profile_id is None:
            return
        try:
            loaded = self.load(self._profile_id)
        except (sqlite3.Error, ValueError):
            log.warning("The roster could not be read for the Arena", exc_info=True)
            return
        self.show_profile(self._profile_id, loaded)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()
        # Whoever goes through the tabs with the arrow keys goes on there.
        keys = not isinstance(QApplication.focusWidget(), QTabBar)
        if self._unasked:
            self._ask_picker(keys)
        elif self.asking is not None and keys:
            self.picker.search.setFocus()

    def state(self) -> object:
        """For the page that takes this one's place with new hero data."""
        return self._profile_id, self.fight, tuple(self._back), self._typed, self.at_home

    def restore(self, state: object) -> None:
        profile, fight, back, typed, at_home = state
        if profile != self._profile_id:
            return
        self.fight, self._back, self._typed, self.at_home = fight, list(back), typed, at_home
        self.asking = None if at_home else self._next_defender()
        self._think()
        self._ask_picker()

    # Shape

    def _set_columns(self, columns: int) -> None:
        """Two columns as in the game: the own side on the left, the Defense Team on the right,
        where it also stands while it is entered. In a narrow window one below the other."""
        if columns == self._columns:
            return
        self._columns, grid = columns, self._grid
        parts = (self.defence_view, self.picker, self.team_view, self.so_far, self.body,
                 self.week)
        for part in parts:
            grid.removeWidget(part)
        if columns == 2:
            for part in (self.picker, self.team_view):
                grid.addWidget(part, 0, 0, 4, 1)
            for row, part in enumerate((self.defence_view, self.so_far, self.body, self.week)):
                grid.addWidget(part, row, 1)
        else:
            grid.addWidget(self.defence_view, 0, 0)
            grid.addWidget(self.picker, 1, 0)
            grid.addWidget(self.team_view, 1, 0)
            for row, part in enumerate((self.so_far, self.body, self.week), 2):
                grid.addWidget(part, row, 0)
        for column in range(2):
            grid.setColumnStretch(column, int(column < columns))
        for row in range(5):
            grid.setRowStretch(row, 0)

    def _shape(self) -> None:
        wide, high = self.width(), self.height()
        beside = wide >= _SIDE_BY_SIDE and wide > 0.9 * high
        self.title.setFont(title_font(15 if wide < 700 else 20))  # a large page has its own
        self._set_columns(2 if beside else 1)
        room = high - 46 - (0 if self.sentence.isHidden() else 26) - (
            0 if self.foot.isHidden() else 62)
        own, entering = not self.team_view.isHidden(), not self.so_far.isHidden()
        there = 0 if self.defence_view.isHidden() else max(204, min(
            460, round(room * (0.44 if beside else 0.25 if own else 0.3))))
        self.defence_view.setFixedHeight(max(1, there))
        # A long name in a narrow place has three lines.
        column = wide / 2 if beside else wide
        self.so_far.set_row(74 if 520 < column < 620 else 58)  # and a very narrow one a small face
        grid, least = self._grid, 0
        if beside:
            self.team_view.setMinimumHeight(240)
            self.team_view.setMaximumHeight(720)
            grid.setRowStretch(1, 0)
            grid.setRowStretch(2, 1)
            grid.setRowStretch(3, int(not self.week.isHidden()))
            self.body.setMaximumHeight(16_777_215)
        else:
            across = wide - 40
            words = min(self.lines.height_for(across) + 70, round(room * 0.3))
            tall = max(260, min(round(across * 0.8), 700, room - there - max(_LEAST_WORDS, words)))
            self.team_view.setFixedHeight(tall)
            grid.setRowStretch(1, int(not own))
            grid.setRowStretch(3, int(own))
            grid.setRowStretch(2, 0)
            listed_ = max(_LEAST_WORDS, min(words, round(room * 0.28)))
            self.body.setMaximumHeight(listed_ if entering else 16_777_215)
            least = there + (tall + _LEAST_WORDS + 16 if own else 236 + (
                90 + listed_ if entering else 0))
        self.body.setMinimumHeight(_LEAST_WORDS if not beside else 0)
        self.area.set_least(least)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wide, high = self.width(), self.height()
        large = is_large(wide, high)
        if large != self._large:
            self._large = large
            self.setStyleSheet(LARGE_TEXT + _LARGE if large else "")
        self._shape()

    def minimumSizeHint(self) -> QSize:
        return super().minimumSizeHint().boundedTo(QSize(600, 440))


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout() is not None:
            _clear(item.layout())
