"""Draft Mode of a Mock Battle: compare the three heroes the game offers, five times.

The heroes and their gear are the game's, so the player's roster plays no part. The coach is
asked as ever, with the offered heroes in its place. The draft itself is the one of the Draft
page, which stores every step; this view holds only the heroes offered at the moment.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from enum import Enum

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import HeroIndex
from draftiqe7.coach.model import EVIDENCE, Basis, Reason, Suggestion
from draftiqe7.db.drafts import LOST, WON
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import Figure, Scope
from draftiqe7.ui.controls import Button, FadeLabel
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import Tag, row_of, wrapped
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import GAP
from draftiqe7.ui.welcome import HeroTiles, scrolled

OFFERED = 3
MOST_TILES = 24  # shown for a typed name
_CARD = 300  # the least width of a hero that is compared


class Step(Enum):
    OFFER = "your pick"
    THEIRS = "their picks"
    BAN = "your ban"
    THEIR_BAN = "their ban"
    END = "after the draft"


class _Face(QWidget):
    def __init__(self, hero: Hero | None, name: str, pictures: HeroPictures, size: int,
                 faded: bool = False) -> None:
        super().__init__()
        self._hero, self._pictures, self._faded = hero, pictures, faded
        self.setFixedSize(size, size)
        self.setToolTip(name + (", banned" if faded else ""))
        self.setAccessibleName(self.toolTip())

    def paintEvent(self, _event) -> None:
        if self._hero is not None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setOpacity(0.35 if self._faded else 1)
            self._pictures.icon(self._hero).paint(painter, QRect(0, 0, self.width(),
                                                                 self.height()))


def telling(reasons: Iterable[Reason]) -> list[Reason]:
    """Those that say something in Draft Mode: not the habits of World Arena, where heroes are
    chosen from a roster and in turn, nor that nothing is on record."""
    return [r for r in reasons if r.basis is not Basis.MET and (
        r.points or r.why or r.basis is not Basis.FACT)]


def best_of(judged: Mapping[str, Suggestion]) -> str | None:
    """Whom the evidence favours, or nobody if it does not or favours two alike."""
    worth = {hero: sum(r.points for r in telling((*s.reasons, *s.risks)))
             for hero, s in judged.items()}
    first = max(worth, key=worth.__getitem__, default=None)
    if first is None or worth[first] <= 0 or [*worth.values()].count(worth[first]) > 1:
        return None
    return first if any(r.points > 0 and r.basis in EVIDENCE
                        for r in telling(judged[first].reasons)) else None


class HeroFacts(QFrame):
    """One hero with what the hero data, the statistics and the coach say."""

    def __init__(self, hero: Hero | None, name: str, pictures: HeroPictures, mark: str,
                 figures: str, judged: Suggestion | None, action: str) -> None:
        super().__init__(objectName="panel")
        self.lines: list[str] = []  # what is written, for tests and screen readers
        self.take = Button(action, objectName="primary" if mark else "")
        self.take.setMinimumHeight(40)
        self.take.setAccessibleName(f"{action}: {name}")
        self.drop = Button("Not this one", objectName="tool")
        self.drop.setAccessibleName(f"{name} was not offered")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(_Face(hero, name, pictures, 64))
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(wrapped(name, "heroName"))
        kind = " ".join(filter(None, (hero.element, hero.hero_class))) if hero else ""
        words.addWidget(wrapped(kind or "No hero data", "muted"))
        head.addLayout(words, 1)
        layout.addLayout(head)
        if mark:
            layout.addWidget(row_of(Tag(mark, "done", "accent")))
        layout.addWidget(self._say(figures, "muted"))
        if judged is not None:
            good, bad = telling(judged.reasons)[:2], telling(judged.risks)[:1]
            for reason in good:
                layout.addWidget(self._say(f"+ {reason.brief or reason.text}"))
            for risk in bad:
                layout.addWidget(self._say(f"– {risk.brief or risk.text}", "muted"))
            if not good and not bad:
                layout.addWidget(self._say("Nothing is on record for or against it here.",
                                           "muted"))
        layout.addStretch()
        layout.addWidget(row_of(self.take, self.drop))

    def _say(self, text: str, name: str = "") -> QWidget:
        self.lines.append(text)
        return wrapped(text, name)


class DraftModeView(QWidget):
    """`draft_page` gives the Draft page of now, whose draft this is."""

    def __init__(self, draft_page: Callable[[], QWidget], catalog: HeroCatalog,
                 pictures: HeroPictures) -> None:
        super().__init__()
        self._draft_page, self._pictures = draft_page, pictures
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)
        self.offered: list[str] = []
        self.cards: dict[str, HeroFacts] = {}
        self._columns = 0

        self.title = FadeLabel(17)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.hint = wrapped(name="muted")
        self._teams = {side: QHBoxLayout() for side in Side}
        teams = QHBoxLayout()
        teams.setSpacing(GAP)
        for side, row in self._teams.items():
            row.setSpacing(4)
            box = QFrame(objectName=side.value)
            inside = QVBoxLayout(box)
            inside.setContentsMargins(10, 6, 10, 8)
            inside.addWidget(QLabel("My team" if side is Side.MINE else "Opponent",
                                    objectName=f"{side.value}Title"))
            inside.addLayout(row)
            teams.addWidget(box, 1)

        self.search = QLineEdit(placeholderText="Type a hero name, then tap")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._enter_first)
        self.tiles = HeroTiles()
        self.tiles.setAccessibleName("Heroes that fit the name. Enter or Space chooses one.")
        self.tiles.setFixedHeight(142)
        self.tiles.tapped.connect(lambda item: self._tapped(item.data(Qt.ItemDataRole.UserRole)))
        self._grid = QGridLayout()
        self._grid.setSpacing(GAP)
        body = QWidget()
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 6, 0)
        inside.addLayout(self._grid)
        inside.addStretch(1)

        self.undo_button = Button(icon("undo"), "Undo")
        self.undo_button.clicked.connect(self._undo)
        self.results = {WON: Button("I won"), LOST: Button("I lost")}
        for result, button in self.results.items():
            button.setMinimumHeight(48)
            button.clicked.connect(lambda _=False, r=result: self._end(r))
        self.end_button = Button("End this draft")
        self.end_button.clicked.connect(lambda _=False: self._draft_page().end_draft())
        self.figures = wrapped(name="muted")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addLayout(teams)
        head = QHBoxLayout()
        head.addWidget(self.title, 1)
        head.addWidget(self.undo_button)
        head.addWidget(self.end_button)
        layout.addLayout(head)
        for part in (self.hint, self.search, self.tiles):
            layout.addWidget(part)
        layout.addWidget(row_of(*self.results.values()))
        layout.addWidget(scrolled(body), 1)
        layout.addWidget(self.figures)

    # Where the draft is

    @property
    def step(self) -> Step:
        draft = self._draft_page().draft
        size = draft.rules.team_size
        for side, picks, ban in ((Side.MINE, Step.OFFER, Step.BAN),
                                 (Side.THEIRS, Step.THEIRS, Step.THEIR_BAN)):
            if len(draft.picks(side)) < size:
                return picks
        return (Step.BAN if not draft.chosen(Kind.FINAL_BAN, Side.MINE) else
                Step.THEIR_BAN if not draft.chosen(Kind.FINAL_BAN, Side.THEIRS) else Step.END)

    def _name(self, hero: str) -> str:
        return self._draft_page()._name(hero)

    def _situation(self):
        """As the Draft page asks the coach, with the offered heroes instead of the roster."""
        page = self._draft_page()
        lent = (*page.draft.picks(Side.MINE), *self.offered)
        return replace(page._situation(), target=None, roster={
            hero: RosterEntry(hero, Readiness.READY) for hero in lent})

    def refresh(self) -> None:
        draft, step = self._draft_page().draft, self.step
        size = draft.rules.team_size
        if step is not Step.OFFER:
            self.offered = []
        mine, theirs = (len(draft.picks(side)) for side in Side)
        self.title.setText({
            Step.OFFER: f"Pick {mine + 1} of {size}: which three?",
            Step.THEIRS: f"Their pick {theirs + 1} of {size}",
            Step.BAN: "Whom do you ban?", Step.THEIR_BAN: "Whom did they ban?",
            Step.END: "Who won?"}[step])
        self.hint.setText({
            Step.OFFER: "Enter the three heroes the game offers, then tap the one you take.",
            Step.THEIRS: "Enter their heroes as soon as you see them.",
            Step.BAN: "One of their five.", Step.THEIR_BAN: "One of your five.",
            Step.END: "The draft is kept in My drafts."}[step])
        for side, row in self._teams.items():
            while row.count():
                if (old := row.takeAt(0).widget()) is not None:
                    old.hide()
                    old.deleteLater()
            banned = draft.chosen(Kind.FINAL_BAN, side.other)
            for hero in draft.picks(side):
                row.addWidget(_Face(self._heroes.get(hero), self._name(hero), self._pictures,
                                    40, hero in banned))
            row.addStretch(1)
            row.addStrut(40)
        for button in self.results.values():
            button.setVisible(step is Step.END)
        self.undo_button.setEnabled(bool(draft.actions or self.offered))
        self.end_button.setVisible(bool(draft.actions) and step is not Step.END)
        self._show_cards(step)
        self._filter()

    def _filter(self) -> None:
        typed = self.search.text().strip()
        wanted = self.step in (Step.OFFER, Step.THEIRS) and len(self.offered) < OFFERED
        self.search.setVisible(wanted)
        self.tiles.setVisible(wanted and bool(typed))
        self.tiles.clear()
        if not self.tiles.isVisibleTo(self):
            return
        taken = {*self.offered, *self._draft_page().draft.picks(
            Side.MINE if self.step is Step.OFFER else Side.THEIRS)}
        found = [hero for _, hero in self._index.best_first(
            typed, (), self._draft_page()._nicknames) if hero.id not in taken]
        for hero in found[:MOST_TILES]:
            item = QListWidgetItem(self._pictures.icon(hero), hero.name)
            item.setData(Qt.ItemDataRole.UserRole, hero.id)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setToolTip(hero.name)
            item.setSizeHint(self.tiles.gridSize())
            self.tiles.addItem(item)
        self.tiles.setCurrentRow(0)

    # The comparison

    def _figures(self, hero: str) -> str:
        """The win rate and how often the hero is picked, with what they rest on."""
        page = self._draft_page()
        stats, group = page._stats, page.group
        found = stats.hero(hero, Scope(group)) if stats and group and stats.freshness(
            Scope(group)).usable else None

        def share(figure: Figure | None) -> str:
            if figure is None:
                return "unknown"
            part = f"{figure.value:.1%}" if figure.value >= 0.001 else "under 0.1%"
            return part + (f" of {figure.sample:,} matches" if figure.sample else "")

        return (f"Won: {share(found.win)}. Picked: {share(found.pick)}." if found else
                "No statistics on this hero.")

    def _show_cards(self, step: Step) -> None:
        for card in self.cards.values():
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = {}
        page = self._draft_page()
        shown = {Step.OFFER: tuple(self.offered), Step.BAN: page.draft.picks(Side.THEIRS),
                 Step.THEIR_BAN: page.draft.picks(Side.MINE)}.get(step, ())
        judged, best = {}, None
        if shown and step is not Step.THEIR_BAN:
            situation = self._situation()
            judged = {hero: page._coach.about(situation, hero)[0]
                      for hero in shown if hero in self._heroes}
            # With one or two of the three entered there is no best one yet.
            if step is Step.BAN or len(shown) == OFFERED:
                best = best_of(judged)
        for hero in shown:
            card = HeroFacts(self._heroes.get(hero), self._name(hero), self._pictures,
                             "" if hero != best else
                             "Best choice" if step is Step.OFFER else "Ban this",
                             self._figures(hero), judged.get(hero),
                             {Step.OFFER: "I take this one", Step.BAN: "I ban this one"}.get(
                                 step, "They banned this one"))
            card.take.clicked.connect(lambda _=False, h=hero: self._enter(h))
            card.drop.clicked.connect(lambda _=False, h=hero: self._drop(h))
            card.drop.setVisible(step is Step.OFFER)
            self.cards[hero] = card
        self._place_cards(anew=True)
        self.figures.setText(page.whose_figures() if judged else "")
        self.figures.setVisible(bool(self.figures.text()))

    def _place_cards(self, anew: bool = False) -> None:
        columns = max(1, min(OFFERED, self.width() // _CARD))
        if columns == self._columns and not anew:
            return
        self._columns = columns
        for card in self.cards.values():
            self._grid.removeWidget(card)
        for place, card in enumerate(self.cards.values()):
            self._grid.addWidget(card, place // columns, place % columns)
        for column in range(OFFERED):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)

    # Entering

    def _enter_first(self) -> None:
        if self.tiles.count():
            self._tapped(self.tiles.item(0).data(Qt.ItemDataRole.UserRole))

    def _tapped(self, hero: str) -> None:
        if self.step is Step.OFFER:
            self.offered.append(hero)
            self.search.clear()
            self.refresh()
        else:
            self._enter(hero)
        self.search.setFocus()

    def _drop(self, hero: str) -> None:
        self.offered.remove(hero)
        self.refresh()

    def _enter(self, hero: str) -> None:
        self.offered = []
        self.search.clear()
        self._draft_page().enter(hero)
        self.refresh()

    def _undo(self) -> None:
        if self.offered:
            self.offered.pop()
        else:
            self._draft_page().undo()
        self.refresh()

    def _end(self, result: str) -> None:
        page = self._draft_page()
        page._set_result(result)
        page.end_draft()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_cards()

    def minimumSizeHint(self) -> QSize:
        return super().minimumSizeHint().boundedTo(QSize(560, 400))
