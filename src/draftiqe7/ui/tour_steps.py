"""What the tour says, and over which parts. The only file to change when a page changes.

**For every new version** `NEWS` at the end needs an entry: one to four steps over the new
places, or `()` for "nothing to show". tests/test_tour.py fails without it. It also goes
through every step here and fails when a part in `PARTS` is not on its page any more.
docs/tester.md says how to keep this up. A step has at most two short sentences.
"""

import logging
import sqlite3
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from draftiqe7 import edition
from draftiqe7.changes import number
from draftiqe7.draft.state import Kind, Side
from draftiqe7.roster import Playstyle, Readiness, RosterEntry
from draftiqe7.stats import TOP, Measure, Scope
from draftiqe7.ui import welcome
from draftiqe7.ui.live_view import Stage
from draftiqe7.ui.match import Mode
from draftiqe7.ui.tour import Step
from draftiqe7.updates.heroes import FIRST_SIZE

log = logging.getLogger("draftiqe7")

TEAM = 5  # heroes that a draft needs
LENT = 25  # heroes lent for the practice draft to who has too few
FILE, FACES = "file", "faces"  # the two ways to the own heroes


class Ground:
    """What the steps stand on: the main window, and what this tour has seen so far."""

    def __init__(self, window) -> None:
        self.window = window
        self.way = ""  # FILE or FACES, once chosen
        self.late = False  # the heroes come later in the tour: they were not there at the start
        self._before: dict[str, object] = {}  # the practice draft at the start of each step
        self._progress = ""
        self.testing = edition.is_tester()

    # What there is

    @property
    def start(self):
        return self.window.care.start

    @property
    def page(self):
        return self.window.draft_page

    @property
    def practice(self):
        return self.page.practice

    @property
    def heroes(self) -> int:
        """In the hero data. A whole draft needs some."""
        return len(self.window.catalog.heroes)

    def roster(self) -> dict[str, RosterEntry]:
        try:
            return self.window._repo.roster(self.window.current_profile_id())
        except sqlite3.Error:
            return {}

    def mine(self) -> int:
        return sum(entry.readiness is Readiness.READY and not entry.unavailable
                   for entry in self.roster().values())

    def styles(self) -> int:
        return sum(box.isChecked() for box in self.start.styles.boxes.values())

    # The pages

    def show(self, widget: QWidget) -> None:
        """One of the app's pages. Practice ends when the tour goes elsewhere."""
        window = self.window
        if widget is not self.page:
            self.practice.stop(follow=False)
        self.leave_guide()
        window.show_page(widget)

    def leave_guide(self) -> None:
        """Back to the app's pages, which read what was chosen in the guide's."""
        window = self.window
        if window.stack.currentIndex():
            window.stack.setCurrentIndex(0)
            window._show_selected()

    def guide_page(self, which: str) -> None:
        """A page of the startup guide without its own words and buttons."""
        self.practice.stop(follow=False)
        start = self.start
        start.lend(True)
        start.show_step(welcome.HEROES if which == welcome.HEROES or which == FACES else which)
        if which == FACES:
            start.show_tiles()
        self.window.stack.setCurrentWidget(start)

    def library(self, view: str) -> None:
        self.show(self.window.library_page)
        self.window.library_page.open_view(view)

    def settings(self, line: str) -> None:
        self.show(self.window.settings_page)
        self.window.settings_page.show_section(line)

    def choose_file(self) -> None:
        page = self.window.import_page
        if page.views.currentWidget() is page._result:  # of an earlier file
            page.views.setCurrentWidget(page._start)
        self.show(page)

    def go_by_faces(self) -> None:
        self.way = FACES
        self.window.care.tour.go_to("faces")

    # The practice draft

    def play(self) -> None:
        """The practice draft at its first question."""
        window, practice = self.window, self.practice
        self.leave_guide()
        if practice.on and practice.started:
            practice.again()
        elif not practice.on:
            practice.lent = {} if practice.missing() == 0 else self.loan()
            window.play(Mode.PRACTICE)
        self._before.clear()

    def loan(self) -> dict[str, RosterEntry]:
        """The heroes players pick most, for this practice alone. Nothing of it is kept."""
        book, found = self.window.stats_book, []
        if book is not None:
            found = [share.hero for share in book.ranking(Measure.PICK, Scope(TOP)) or ()]
        found += [hero.id for hero in self.window.catalog.heroes]
        return {hero: RosterEntry(hero, Readiness.READY)
                for hero in list(dict.fromkeys(found))[:LENT]}

    def played(self, key: str) -> Callable[[], None]:
        """Remembers the draft at the start of this step, so that Back can bring it back."""
        self._before.setdefault(key, self.page.draft)

    def play_back(self, key: str) -> None:
        before = self._before.get(key)
        if before is not None and before != self.page.draft:
            self.practice._timer.stop()
            self.page._change(before)

    def picks(self) -> int:
        return len(self.page.draft.picks(Side.MINE))

    def my(self, kind: Kind) -> bool:
        """It is the player's step of this kind, and there is something to tap."""
        page = self.page
        target = page.target
        return (self.practice.started and target is not None and target.side is Side.MINE
                and target.kind is kind and (bool(page.live.board.options) or not page.waiting))

    def has(self, kind: Kind) -> bool:
        """The player's own steps of this kind are finished."""
        draft = self.page.draft
        if kind is Kind.FINAL_BAN:
            return bool(draft.chosen(kind, Side.MINE))
        turn = draft.turn()
        return self.practice.started and (turn is None or turn.kind is not kind)

    def take(self) -> None:
        """The player's step, as suggested; without a suggestion any hero the rules allow."""
        page, live = self.page, self.page.live
        options = live.board.options
        if options:
            page.enter(options[0].hero_id)
        elif page.model.items:
            page.enter(page.model.items[0].hero.id)

    def over(self) -> bool:
        """The bans are done, and the plan is there if there is one."""
        return (self.practice.started and self.page.live.stage is Stage.END
                and not self.page.waiting)

    # Said by the tour

    def escape(self) -> bool:
        """Escape closes open reasons first."""
        live = self.page.live
        if live.isVisible() and live.reading is not None:
            live.close_reasons()
            return True
        return False

    def progress(self, text: str, done: int, total: int) -> None:
        self._progress = f"{text}: {done} of {total}" if total else text

    @property
    def collecting(self) -> bool:
        updates = self.window.updates
        return updates is not None and updates.running is not None

    @property
    def coming(self) -> bool:
        """The heroes are not here yet, or the statistics, which the suggestions rest on, are
        still being fetched after them."""
        updates = self.window.updates
        return not self.heroes or updates is not None and any(
            job is not None and job.channel is self.window.stats_channel
            for job in (updates._job, *updates._jobs))

    def suggests(self) -> bool:
        return bool(self.page.live.board.options)

    def problem(self) -> str:
        window = self.window
        if window.updates is None or self.collecting:
            return ""
        return window.updates.of(window.hero_channel).problem or ""

    def later(self, step: Step) -> bool:
        """It will exist once the heroes are here. So the count does not grow in the middle."""
        return self.late and not self.heroes and (
            step.key in ("way", "no heroes", "arena", "meta") or step in DRAFT)

    def more(self, step: Step) -> str:
        """How far the first collection is, while there are no heroes."""
        if not self.coming or step.key not in ("wait", "styles", "league"):
            return ""
        if self.collecting:
            return self._progress or "Getting the heroes."
        problem = self.problem()
        return f"That did not work: {problem}" if problem else ""


def _import_parts(page) -> tuple:
    """Where the file is chosen, with the sentences around the button; then what it holds."""
    column = page.choose_button.parentWidget()
    return (page.choose_button, page.content, page.problem,
            *column.findChildren(QLabel, options=Qt.FindChildOption.FindDirectChildrenOnly))


# The parts that can be lit, by name. Each gives the widgets that make one lit area; those
# not in view are left out.
PARTS: dict[str, Callable[[Ground], tuple]] = {
    "collect": lambda g: (g.window.offer,),
    "way file": lambda g: (g.start.file_card,),
    "way faces": lambda g: (g.start.tap_card,),
    "faces": lambda g: (g.start._tap,),
    "import": lambda g: _import_parts(g.window.import_page),
    "own heroes": lambda g: (g.window.heroes_page.wall,),
    "add heroes": lambda g: (g.window.heroes_page.update_button, g.window.heroes_page.add_button),
    "styles": lambda g: (g.start.styles,),
    "leagues": lambda g: (g.start.league_part,),
    "start draft": lambda g: (g.window.home.start_button, g.window.home._choices),
    "home facts": lambda g: (g.window.home._facts,),
    "who first": lambda g: (*g.page.live.start.buttons.values(),),
    "choices": lambda g: (g.page.search, g.page._filter_row, g.page.live.board, g.page.finding,
                          g.page.live.reasons),
    "words of the step": lambda g: (g.page.live.band,),
    "best choice": lambda g: (g.page.live.board.cards[0] if g.suggests()
                              else g.page.live.nothing,),
    "teams": lambda g: (*g.page.live.teams.values(),),
    "undo": lambda g: (g.page.live.undo_button,),
    "plan": lambda g: ((g.page.live.fight,) if g.page.live.fight.isVisible()
                       else (g.page.live.lineup, *g.page.live.teams.values())),
    "result": lambda g: (g.page.live._practised,),
    "defense": lambda g: (g.window.arena_page.defence_view, g.window.arena_page.picker),
    "meta search": lambda g: (g.window.meta_page.search,),
    "most picked": lambda g: (g.window.meta_page.picked, g.window.meta_page.nothing),
    "news": lambda g: (g.window.meta.buttons["News"],),
    "news page": lambda g: (g.window.news_page.area, g.window.news_page.empty),
    "questions": lambda g: (g.window.library_page.questions,),
    "report": lambda g: (g.window.report_button,),
    "guide line": lambda g: (g.window.care.first,),
    "ask line": lambda g: (g.window.asking_line,),
}


def find(ground: Ground, name: str) -> tuple:
    return PARTS[name](ground)


# Practice steps begin again at its first question after the app was closed in the middle.
PRACTICE = "who first"


def _practice(key: str, title: str, text: str, parts: tuple[str, ...], ready, **more) -> Step:
    def go(g: Ground) -> None:
        if not (g.practice.on and g.practice.started):  # it was ended meanwhile
            g.play()
            g.practice.begin(Side.MINE)
        g.window.show_page(g.page)
        g.played(key)

    return Step(key, title, text, parts, go, when=lambda g: g.heroes >= 20, ready=ready,
                waiting=lambda g: ("The opponent is choosing." if g.practice.waiting
                                   else "One moment."),
                begin=PRACTICE, back=lambda g: g.play_back(key), **more)


WELCOME = Step(
    "welcome", "Welcome to DRAFTIQ",
    "It helps you pick and ban in World Arena (RTA). You tap what happens in the game, the app "
    "suggests, and you decide.",
    go=lambda g: g.show(g.window.home))

COLLECT = Step(
    "collect", "First, the heroes",
    f"The app needs the heroes and their pictures once, {FIRST_SIZE}. Tap Collect hero data; it "
    "goes on while you look around.",
    ("collect",), lambda g: g.show(g.window.home), when=lambda g: not g.heroes,
    done=lambda g: g.collecting or bool(g.heroes),
    do_it=lambda g: g.window.updates_section.collect(), onward=True)

WAIT = Step(
    "wait", "The heroes are on their way",
    "The tour goes on by itself when they are here. You can also close the app and go on later.",
    go=lambda g: g.show(g.window.home), when=lambda g: g.late and g.coming,
    done=lambda g: not g.coming, onward=True,
    do_it=lambda g: g.window.updates_section.collect(), do_words="Collect hero data",
    may_do=lambda g: not g.collecting)


def _again_way(g: Ground) -> None:
    g.way = ""


HEROES = (
    Step("way", "Which heroes do you have?",
         "Do you use the Fribbels Optimizer? Then take your own file from it; otherwise tap your "
         "heroes.",
         ("way file", "way faces"), lambda g: g.guide_page(welcome.HEROES),
         when=lambda g: bool(g.heroes),
         done=lambda g: g.way != "", onward=True, back=_again_way,
         do_it=lambda g: setattr(g, "way", "later"),
         do_words=lambda g: "Keep those I have" if g.roster() else "Later, lend me some"),
    Step("file", "Your own Fribbels file",
         "Tap Choose file and take the save file of your optimizer. Look at what the app found, "
         "then tap Yes, take them.",
         ("import",), lambda g: g.choose_file(), when=lambda g: g.way == FILE,
         done=lambda g: g.window.import_page.views.currentWidget() is g.window.import_page._result,
         onward=True, do_it=lambda g: g.go_by_faces(), do_words="Tap them instead", begin="way"),
    Step("faces", "Tap the heroes you have geared",
         "Tap at least five; a gold frame means the hero is yours. To find one, type a part of "
         "the name.",
         ("faces",), lambda g: g.guide_page(FACES), when=lambda g: g.way == FACES,
         done=lambda g: g.mine() >= TEAM,
         do_it=lambda g: g.window.care.tour.next(), do_words="Later, lend me some", begin="way"),
    Step("own heroes", "Your heroes",
         "Here they are, in groups by how well they are geared. Only Ready heroes are suggested; "
         "tap one to change it.",
         ("own heroes",), lambda g: g.show(g.window.heroes_page),
         when=lambda g: bool(g.heroes and g.roster())),
    Step("no heroes", "Here you add your heroes",
         "Take them from Fribbels, or add them by hand. For the practice draft the app lends you "
         "some.",
         ("add heroes",), lambda g: g.show(g.window.heroes_page),
         when=lambda g: bool(g.heroes) and not g.roster()),
)

LIKES = (
    Step("styles", "How do you like to win?",
         "Tap one or more. It changes the order of the suggestions and never hides a hero.",
         ("styles",), lambda g: g.guide_page(welcome.STYLE), done=lambda g: g.styles() > 0,
         do_it=lambda g: g.start.styles.boxes[Playstyle.STANDARD].setChecked(True)),
    Step("league", "Which league are you in?",
         "The app then looks at matches of your league. If you have no rank yet, tap I don't "
         "know.",
         ("leagues",), lambda g: g.guide_page(welcome.STYLE),
         done=lambda g: True),  # "I don't know" is an answer, and stands ticked at the start
)

HOME = Step(
    "home", "This is Home",
    "The gold button starts a draft. Below it stand your heroes, your league and your playstyle; "
    "tap one to change it.",
    ("start draft", "home facts"), lambda g: g.show(g.window.home))

DRAFT = (
    Step("own way", "Don't trust a suggestion?",
         "The suggestions are not good enough yet. Go your own way whenever you know better, and "
         "tell the app why: that helps most.",
         go=lambda g: g.show(g.window.home), when=lambda g: g.heroes >= 20),
    Step(PRACTICE, "Now a practice draft",
         "The app plays the opponent, and nothing is saved. In a match the game shows who picks "
         "first; here you choose.",
         ("who first",), Ground.play, when=lambda g: g.heroes >= 20,
         done=lambda g: g.practice.started, onward=True,
         do_it=lambda g: g.practice.begin(Side.MINE)),
    _practice("pre-bans", "Pre-bans",
              "Both sides ban heroes before the picks, and nobody can use those. Tap a picture, "
              "or type a name and press Enter.",
              ("words of the step", "choices"), lambda g: g.my(Kind.PRE_BAN) or g.has(Kind.PRE_BAN),
              done=lambda g: g.has(Kind.PRE_BAN), do_it=Ground.take, onward=True),
    _practice("reasons", "Why this hero?",
              lambda g: (
                  "Your turn to pick. The large picture is the best choice; the words on it say "
                  "why, and the ? tells you more." if g.suggests() else
                  "Your turn to pick. The app suggests only what it can explain; when it cannot, "
                  "it says here what is missing."),
              ("best choice",), lambda g: g.my(Kind.PICK)),
    _practice("pick", "Your first pick",
              "Tap whom you take, suggested or not. In a match, always enter the hero you really "
              "took in the game.",
              ("words of the step", "choices"), lambda g: g.my(Kind.PICK) or g.picks() > 0,
              done=lambda g: g.picks() > 0, do_it=Ground.take, onward=True),
    _practice("teams", "Both teams",
              "Every pick and ban stands here, yours in gold and theirs in purple. Undo takes "
              "back a wrong tap.",
              ("teams", "undo"), lambda g: g.practice.started),
    _practice("third", "The third pick has Ban Protection",
              "The opponent cannot ban your third pick. The app says which hero to keep for it.",
              ("words of the step", "choices"), lambda g: g.my(Kind.PICK) or g.picks() >= 3,
              done=lambda g: g.picks() >= 3, do_it=Ground.take, onward=True),
    _practice("rest", "Fill your team",
              "The suggestions change with every pick of both sides. Take your last two heroes.",
              ("words of the step", "choices"), lambda g: g.my(Kind.PICK) or g.has(Kind.PICK),
              done=lambda g: g.picks() >= TEAM, do_it=Ground.take, onward=True),
    _practice("ban", "The last ban",
              "Each side now bans one hero of the other. Tap the one you do not want to fight.",
              ("words of the step", "choices"),
              lambda g: g.my(Kind.FINAL_BAN) or g.has(Kind.FINAL_BAN),
              done=lambda g: g.has(Kind.FINAL_BAN), do_it=Ground.take, onward=True),
    _practice("plan", "Before the battle",
              "Four against four. Here stands where to place your heroes in the game, and how to "
              "play them.",
              ("plan",), Ground.over),
    _practice("result", "After the battle",
              "In a match, tap Won or Lost here. Then come a few short questions, for example why "
              "you went your own way; each can be skipped.",
              ("result",), Ground.over),
)

REST = (
    Step("arena", "Arena",
         "Tap the four heroes of the Defense Team in front of you. The app then suggests an "
         "Offense Team from your heroes.",
         ("defense",), lambda g: g.show(g.window.arena_page), when=lambda g: g.heroes >= 20),
    Step("meta", "Meta: what others play",
         "The heroes picked and banned most. Type a name to see who beats that hero.",
         ("meta search", "most picked"), lambda g: g.show(g.window.meta_page),
         when=lambda g: bool(g.heroes)),
    Step("news", "News",
         "What a new patch changed, your own heroes first. The app reads it from the publisher's "
         "notices.",
         ("news", "news page"), lambda g: g.show(g.window.news_page)),
)

QUESTIONS = Step(
    "questions", "Questions for you",
    "You know the game, so the app has short questions for you. Skip any you like.",
    ("questions",), lambda g: g.library("questions"),
    when=lambda g: g.window.library_page.questions is not None)

REPORT = Step(
    "report", "Something odd, a question or a wish?",
    "Tap this sign and write a few words. The app sends nothing: it saves one file, and you send "
    "that to whoever gave you DRAFTIQ.",
    ("report",), lambda g: g.show(g.window.home))

DONE = Step(
    "done", "That is all. Have fun!",
    "This tour stays here in Settings. DRAFTIQ is a test version for our household, so please do "
    "not pass it on.",
    ("guide line",), lambda g: g.settings("Startup guide"))


def full(late: bool) -> tuple[Step, ...]:
    """The whole tour. `late`: the heroes are still to come, so what can be done without
    them is first."""
    if late:
        return (WELCOME, COLLECT, *LIKES, WAIT, *HEROES, HOME, *DRAFT, *REST, QUESTIONS, REPORT,
                DONE)
    return (WELCOME, *HEROES, *LIKES, HOME, *DRAFT, *REST, QUESTIONS, REPORT, DONE)


# What is new, by version: one to four steps, or () for "nothing to show". "Show me" on the
# patch notes of the tester version leads through them; what the notes say is in changes.py.
MOST_NEWS = 4
NEWS: dict[str, tuple[Step, ...]] = {
    "0.12.3": (
        Step("0.12.3 tour", "New: a tour of the whole app",
             "It shows every page and plays a practice draft with you. Show me around starts it, "
             "whenever you want.",
             ("guide line",), lambda g: g.settings("Startup guide")),
        Step("0.12.3 own way", "New: tell the app why",
             "Go your own way whenever you do not trust a suggestion; after the draft the app asks "
             "why, with short questions. Here you switch them on or off.",
             ("ask line",), lambda g: g.settings("Ask me after a draft")),
    ),
    "0.12.2": (
        Step("0.12.2 report", "New: a report holds the whole draft",
             "Tap this sign when a suggestion was strange. The file now holds every step of the "
             "draft and what the app suggested.",
             ("report",), lambda g: g.show(g.window.home)),
    ),
}


def news(seen: str | None, now: str) -> tuple[Step, ...]:
    """What came after the version seen last, the newest first. `None`: only this version's."""
    found = [steps for version, steps in
             sorted(NEWS.items(), key=lambda item: number(item[0]), reverse=True)
             if number(version) <= number(now)
             and (version == now if seen is None else number(version) > number(seen))]
    return tuple(step for steps in found for step in steps)[:MOST_NEWS]
