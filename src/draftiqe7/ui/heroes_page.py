"""Heroes: who do I have, and are they geared?

The heroes stand as pictures in groups by readiness. A tap opens one: beside the pictures,
below them in an upright window, in their place in a narrow one. Changing many at once is
done here with "Choose several", or in the list (roster_page.py). The import
(import_page.py) opens from "Update from Fribbels", which is the gold button only while there
is something to update.

Everything is stored at once through the same repository the list uses. Showing never stores.
"""

import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import nicknames
from draftiqe7.account.readiness import Proposal
from draftiqe7.catalog import ANY, HeroIndex, fold, without_gear_words
from draftiqe7.coach.builds import Builds
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.repositories import AppSettings, Profile, ProfileRepository
from draftiqe7.knowledge.nicknames import common
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import TOP, Scope, StatsBook, group_name
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui import heroes_state
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.controls import Button, Empty
from draftiqe7.ui.filter_parts import (
    FASTEST,
    ORDERS,
    choose,
    filter_box,
    order_box,
    speed_box,
    stored_speed,
)
from draftiqe7.ui.hero_details import SET_ASIDE, STEPS, HeroDetails, Known, nicknames_of
from draftiqe7.ui.hero_wall import HeroWall, Item
from draftiqe7.ui.heroes_state import GONE
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.roster_page import NO_GEAR, credit_words, not_geared
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import LARGE_TEXT, TYPE, as_title, is_large, page_margin

log = logging.getLogger("draftiqe7")

UNAVAILABLE, NOT_OWNED = "unavailable", "not_owned"
GROUPS = (*((level.value, name) for level, name in STEPS.items()),
          (UNAVAILABLE, "Unavailable"), (NOT_OWNED, "Not owned"))
BESIDE, UPRIGHT = 960, 760  # from these widths on the details stand beside or below
SLICE = 0.02  # seconds of storing at a time, so that the window never stands still


def percent(share: float) -> str:
    return "less than 1%" if 0 < share < 0.01 else f"{share:.0%}"


@dataclass(frozen=True)
class Seen:
    """What the page reads of a profile. The first three as in the list."""

    profile: Profile
    roster: dict[str, RosterEntry]
    proposals: dict[str, Proposal]
    speeds: dict[str, int] = field(default_factory=dict)  # as the import has them

    def __getitem__(self, place: int):
        return (self.profile, self.roster, self.proposals)[place]


def played_words(book: StatsBook | None, league: str | None, hero_id: str,
                 speed: int | None = None) -> tuple[tuple[str, ...], str]:
    """How others play a hero: only what the statistics on this PC have, and until when."""
    if book is None:
        return (), ""
    said, dates = [], []
    builds = Builds(book, league, str)
    usual = builds.usual(hero_id)
    for group in dict.fromkeys((league or TOP, TOP)):
        scope = Scope(group)
        found = book.hero(hero_id, scope)
        if found is None:
            continue
        lines = []
        if not said:
            words = f"{group_name(group)}: picked in {percent(found.pick.value)} of matches"
            if found.ban is not None:
                words += f", then banned in {percent(found.ban.value)} of those"
            lines.append(f"{words}.")
        for title, worn in (("Usual sets", () if usual.builds else found.sets),
                            ("Usual Artifact", found.artifacts)):
            if worn:
                lines.append(f"{title}{'' if group != TOP else ' of top players'}: "
                             f"{', '.join(worn[0].names)} ({percent(worn[0].figure.value)}).")
        if lines:
            said += lines
            fresh = book.freshness(scope)
            dates.append(f"{group_name(group)}: until {found.origin.until:%d %b %Y}"
                         + ("" if fresh.usable else f". {fresh.text}"))
    if usual.text:
        said.append(f"Usually built: {usual.text} "
                    f"{builds.beside_others(hero_id, speed)}".rstrip())
        dates.append(usual.origin)
    return tuple(said), "\n".join(dates)


class _PickingBar(QFrame):
    """What to do with the heroes that are ticked."""

    def __init__(self) -> None:
        super().__init__(objectName="reminder")
        self.title = wrapped(name="reminderTitle")
        self.levels = {level: Button(name) for level, name in STEPS.items()}
        for level, button in self.levels.items():
            button.setAccessibleName(f"Set the chosen heroes to {STEPS[level]}")
        self.more = Button("More…")
        self.none = Button("Untick all")
        self.done = Button("Done")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        layout.addWidget(self.title)
        layout.addWidget(row_of(*self.levels.values(), self.more, self.none, self.done))

    def say(self, count: int, left: int | None = None) -> None:
        if left is not None:
            self.title.setText(f"Saving… {left} to go")
        elif count:
            self.title.setText(f"{count} chosen. How ready are they?")
        else:
            self.title.setText("Tap the heroes you want to change")
        for button in (*self.levels.values(), self.more, self.none):
            button.setEnabled(bool(count) and left is None)
        self.done.setEnabled(left is None)


class HeroesPage(QWidget):
    changed = Signal()  # ownership, readiness or anything else of a hero
    names_changed = Signal()  # a nickname
    kept = Signal(str)  # a short confirmation
    list_wanted = Signal()
    import_wanted = Signal(object)  # the file to read at once, or None
    meta_wanted = Signal(str)  # a hero ID
    gold_changed = Signal()
    _looked = Signal(int, object)

    def __init__(self, repo: ProfileRepository, catalog: HeroCatalog, portraits: PortraitStore,
                 pictures: HeroPictures, art: ArtLoader, *, settings: AppSettings | None = None,
                 imports: ImportRepository | None = None, stats: StatsBook | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self._repo, self._catalog, self._settings = repo, catalog, settings
        self._imports, self._stats = imports, stats
        self._index = HeroIndex(catalog)
        self._heroes: dict[str, Hero] = {hero.id: hero for hero in catalog.heroes}
        self._profile_id: int | None = None
        self._seen: Seen | None = None
        self._names: dict[str, str] = {}  # the player's nicknames as typed
        self._own: dict[str, str] = {}  # the same, folded
        self._common: dict[str, tuple[str, ...]] = {}
        for name, meant in common().items():
            for hero_id in meant:
                self._common[hero_id] = (*self._common.get(hero_id, ()), name)
        self._edited: set[str] = set()  # changed since the filters were: they stay in view
        self._outdated = False
        self._newer: Path | None = None  # the import file, saved again since it was taken
        self._jobs: list[str] = []
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._looked.connect(self._file_looked_at)
        self._form: tuple = ()
        self.setAccessibleName("Heroes")

        # The title, and the ways to change much at once
        self.title = QLabel("Your heroes")
        self.update_button = Button(icon("import"), "Update from Fribbels")
        self.update_button.clicked.connect(lambda: self.import_wanted.emit(self._newer))
        self.add_button = Button(icon("add"), "Add heroes", checkable=True)
        self.add_button.setAccessibleName("Add heroes")
        self.add_button.setToolTip("Show the heroes you don't own, to add some by hand")
        self.add_button.toggled.connect(self._add_heroes)
        self.several_button = Button("Choose several", checkable=True)
        self.several_button.setToolTip("Tick heroes and change them together")
        self.several_button.toggled.connect(self._pick_several)
        self.list_button = Button("Show as a list")
        self.list_button.setAccessibleName("Show as a list")
        self.list_button.setToolTip("All heroes in rows, with every filter")
        self.list_button.clicked.connect(self.list_wanted)
        self._actions = row_of(self.update_button, self.add_button, self.several_button,
                               self.list_button)
        self._top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._top.setSpacing(12)
        self._top.addWidget(self.title)
        self._top.addWidget(self._actions, 1)

        # What is in view
        self.search = QLineEdit(placeholderText="Name, element, class or “no gear”")
        self.search.setAccessibleName("Search heroes by name, element, class or no gear")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(200)
        self.search.textChanged.connect(self._searched)
        self.search.returnPressed.connect(self._open_first)
        heroes = catalog.heroes
        self.element_filter = filter_box(
            "element", catalog.elements, any(h.element is None for h in heroes))
        self.class_filter = filter_box(
            "class", catalog.classes, any(h.hero_class is None for h in heroes))
        self.speed_from = speed_box("Speed at least")
        self.order_box = order_box()
        speed = QWidget()
        inside = QHBoxLayout(speed)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(6)
        inside.addWidget(QLabel("Speed at least"))
        inside.addWidget(self.speed_from)
        for box in (self.element_filter, self.class_filter, self.order_box):
            box.currentIndexChanged.connect(self._filters_changed)
        self.speed_from.valueChanged.connect(self._filters_changed)
        self.clear_button = Button(icon("close"), "Clear filters")
        self.clear_button.clicked.connect(self.clear_filters)
        self.clear_button.hide()
        self._filters = row_of(self.search, self.element_filter, self.class_filter, speed,
                               self.order_box, self.clear_button)

        self.wall = HeroWall(pictures, portraits, GROUPS)
        self.wall.opened.connect(self.open_hero)
        self.wall.ticks_changed.connect(self._say_chosen)
        self.wall.folded.connect(lambda: heroes_state.change(
            self._settings, self._profile_id,
            **{heroes_state.FOLDED: self.wall.folded_keys() or GONE}))
        self.include_built = QCheckBox("Also suggest Built heroes")
        self.include_built.toggled.connect(lambda on: self._store(
            lambda: self._repo.set_include_built(self._profile_id, on)))
        self.wall.groups[Readiness.BUILT.value].head.put(self.include_built)
        self.credit = wrapped(credit_words(catalog), "muted")
        self.credit.setToolTip("\n".join(source.attribution for source in catalog.sources))
        self.wall.add_below(self.credit)
        self.empty = Empty("search")
        self.more_button = Button(objectName="link")  # heroes the search found, not owned
        self.more_button.clicked.connect(lambda: self.add_button.setChecked(True))
        self.more_button.hide()
        self.bar = _PickingBar()
        for level, button in self.bar.levels.items():
            button.clicked.connect(lambda _=False, one=level: self._set_chosen(one))
        self.bar.more.clicked.connect(self._open_more)
        self.bar.none.clicked.connect(self._untick)
        self.bar.done.clicked.connect(lambda: self.several_button.setChecked(False))
        self.bar.hide()

        self.main = QWidget()
        main = QVBoxLayout(self.main)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(12)
        main.addLayout(self._top)
        main.addWidget(self._filters)
        main.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignLeft)
        self._views = QStackedWidget()
        self._views.addWidget(self.wall)
        self._views.addWidget(self.empty)
        main.addWidget(self._views, 1)
        main.addWidget(self.bar)

        self.details = HeroDetails(catalog, art, pictures)
        self.details.hide()
        self.details.closed.connect(self.close_details)
        self.details.readiness_chosen.connect(self._set_readiness)
        self.details.speed_chosen.connect(lambda value: self._change(
            lambda hero_id: self._repo.set_speed(self._profile_id, hero_id, value)))
        self.details.set_aside.connect(lambda on: self._change(
            lambda hero_id: self._repo.set_unavailable(self._profile_id, hero_id, on)))
        self.details.nickname_added.connect(self._add_nickname)
        self.details.nickname_removed.connect(self._remove_nickname)
        self.details.meta_wanted.connect(
            lambda: self.meta_wanted.emit(self.details.known.hero.id))

        self._body = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._body.setSpacing(16)
        self._body.addWidget(self.main, 1)
        self._body.addWidget(self.details)
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self._escape)
        self._next_job = QTimer(self, singleShot=True, interval=0)
        self._next_job.timeout.connect(self._work)
        self._job: Callable[[str], object] | None = None
        self._job_words = ""

    # Reading

    def load(self, profile_id: int) -> Seen:
        """Read everything this page shows for a profile, without storing anything."""
        imports = self._imports
        return Seen(self._repo.get(profile_id), self._repo.roster(profile_id),
                    imports.proposals(profile_id) if imports else {},
                    imports.speeds(profile_id) if imports else {})

    def show_profile(self, profile_id: int, loaded: Seen | None = None) -> None:
        self._finish_jobs()
        other = profile_id != self._profile_id
        self._seen = loaded or self.load(profile_id)
        self._profile_id = profile_id
        self._outdated = False
        self._edited.clear()
        self._read_names()
        stored = heroes_state.read(self._settings, profile_id)
        for box, key in ((self.element_filter, "element"), (self.class_filter, "class"),
                         (self.order_box, "order")):
            choose(box, stored.get(key, ANY))
        self._quietly(self.speed_from, lambda w: w.setValue(stored_speed(stored.get("from"))))
        folded = stored.get(heroes_state.FOLDED)
        self.wall.set_folded(key for key in folded if isinstance(key, str))\
            if isinstance(folded, list) else self.wall.set_folded(())
        if other:
            self._newer = None
            self.several_button.setChecked(False)
            self._quietly(self.add_button, lambda w: w.setChecked(False))
            if not self.details.isHidden():
                self.close_details(focus=False)
        self._look_at_file(stored)
        self.refresh()

    def outdated(self) -> None:
        """Something was changed elsewhere. It is read when this page is looked at."""
        self._outdated = True
        if self.isVisible():
            self._reread()
            self.refresh()

    def _reread(self) -> None:
        self._outdated = False
        try:
            self._seen = self.load(self._profile_id)
        except sqlite3.Error:  # keep the last values read
            log.warning("Could not reread", exc_info=True)

    def _read_names(self) -> None:
        if self._settings is None:
            return
        try:
            self._names = nicknames.load(self._settings, self._profile_id)
        except sqlite3.Error:
            log.warning("Could not read the nicknames", exc_info=True)
        self._own = {fold(name): hero for name, hero in self._names.items()}

    # The import file

    def _look_at_file(self, stored: dict) -> None:
        kept, profile_id = heroes_state.file_of(stored), self._profile_id
        if kept is None:
            self._file_looked_at(profile_id, None)
            return

        def look() -> None:
            found = heroes_state.newer(kept)
            try:
                self._looked.emit(profile_id, found)
            except RuntimeError:
                pass  # the window has gone in the meantime

        self._pool.start(look)

    def _file_looked_at(self, profile_id: int, found: Path | None) -> None:
        if profile_id == self._profile_id:
            self._newer = found
            self._show_gold()

    @property
    def gold(self) -> bool:
        """Whether this page has something more urgent than a draft."""
        return self.update_button.objectName() == "primary"

    def _show_gold(self) -> None:
        nobody = bool(self._heroes) and self._seen is not None and not self._seen.roster
        wanted = self._newer is not None or nobody
        self.update_button.setToolTip(
            "Your file was saved again since the last import. Nothing is stored before you say yes"
            if self._newer else "Take heroes, gear and speeds from the optimizer's save file")
        self.update_button.setAccessibleDescription(self.update_button.toolTip())
        if wanted != self.gold:
            self.update_button.setObjectName("primary" if wanted else "")
            self.update_button.setIcon(icon("import", "on_accent" if wanted else "text"))
            self.update_button.update()
            self.gold_changed.emit()

    # Filters

    def _filters_changed(self) -> None:
        heroes_state.change(
            self._settings, self._profile_id,
            **{key: box.currentData() if box.currentIndex() > 0 else GONE for box, key in (
                (self.element_filter, "element"), (self.class_filter, "class"),
                (self.order_box, "order"))},
            **{"from": self.speed_from.value() or GONE})
        self._edited.clear()
        self._show_groups()

    def _searched(self) -> None:
        self._edited.clear()
        self._show_groups()
        self.wall.verticalScrollBar().setValue(0)

    def _filtered(self) -> bool:
        return bool(self.search.text().strip() or self.speed_from.value()
                    or self.element_filter.currentIndex() > 0
                    or self.class_filter.currentIndex() > 0)

    def clear_filters(self) -> None:
        for box in (self.element_filter, self.class_filter):
            choose(box, ANY)
        self._quietly(self.speed_from, lambda w: w.setValue(0))
        self._quietly(self.search, lambda w: w.clear())
        self._filters_changed()
        self.search.setFocus()

    def _fits(self) -> set[str]:
        """The heroes that the search and the boxes leave."""
        typed, bare = without_gear_words(self.search.text())
        found = {hero.id for hero in self._index.find(
            typed, self._own, element=self.element_filter.currentData(),
            hero_class=self.class_filter.currentData())}
        if bare:
            found = {hero_id for hero_id in found if not_geared(self._seen, hero_id)}
        least = self.speed_from.value()
        if least:
            roster = self._seen.roster
            found = {hero_id for hero_id in found if hero_id in roster
                     and (roster[hero_id].speed or 0) >= least}
        return found | self._edited

    # Showing

    def refresh(self) -> None:
        """Make everything match what was last read, without storing anything."""
        self._quietly(self.include_built,
                      lambda w: w.setChecked(self._seen.profile.include_built))
        self._show_gold()
        self._show_groups()
        if not self.details.isHidden() and self.details.known is not None:
            self._show_details(self.details.known.hero.id)

    def _group_of(self, hero_id: str) -> str:
        entry = self._seen.roster.get(hero_id)
        if entry is None:
            return NOT_OWNED
        return UNAVAILABLE if entry.unavailable else entry.readiness.value

    def _show_groups(self) -> None:
        if self._seen is None:
            return
        fits = self._fits()
        found: dict[str, list[Item]] = {key: [] for key, _ in GROUPS}
        for hero in self._in_order():
            if hero.id in fits:
                found[self._group_of(hero.id)].append(self._item(hero))
        adding = self.add_button.isChecked()
        beyond = 0
        if not adding:
            beyond = sum(item.hero.id not in self._edited for item in found[NOT_OWNED])
            found[NOT_OWNED] = [item for item in found[NOT_OWNED]
                                if item.hero.id in self._edited]
        self.wall.show_groups(found)
        typed = bool(self.search.text().strip())
        self.more_button.setVisible(bool(typed and beyond))
        self.more_button.setText(
            f"{beyond} more you don't own" if any(found.values()) else
            f"{beyond} found among the heroes you don't own")
        self.clear_button.setVisible(self._filtered())
        nobody = not any(found.values())
        if nobody:
            self._say_nobody()
        self._views.setCurrentWidget(self.empty if nobody else self.wall)

    def _say_nobody(self) -> None:
        if not self._heroes:
            self.empty.say("No heroes yet", "The hero data is not installed.")
        elif self._filtered():
            self.empty.say("No hero of yours fits", "Change the search or the filters above.")
        else:
            self.empty.say("Whom do you have?", "Update from Fribbels brings them with their "
                           "gear, or add them by hand.")

    def _in_order(self) -> list[Hero]:
        order = self.order_box.currentData()
        heroes = list(self._catalog.heroes)
        if order not in ORDERS:
            return heroes
        roster = self._seen.roster

        def rank(hero: Hero) -> tuple[int, int]:
            """With a speed first, then those without gear, then the unknown."""
            entry = roster.get(hero.id)
            if entry and entry.speed is not None:
                return 0, -entry.speed if order == FASTEST else entry.speed
            return (1 if not_geared(self._seen, hero.id) else 2), 0

        return sorted(heroes, key=rank)

    def _item(self, hero: Hero) -> Item:
        entry, below = self._seen.roster.get(hero.id), ""
        if entry is not None and entry.speed is not None:
            below = f"Speed {entry.speed}"
        elif entry is not None and not_geared(self._seen, hero.id):
            below = NO_GEAR.capitalize()
        said = [hero.name]
        if entry is None:
            said.append("Not owned")
        else:
            said.append(STEPS[entry.readiness])
            if entry.unavailable:
                said.append("Unavailable")
        said += [below, " ".join(filter(None, (hero.element, hero.hero_class)))]
        return Item(hero, below, ". ".join(filter(None, said)))

    # The details

    def open_hero(self, hero_id: str) -> None:
        opening = self.details.isHidden()
        self._show_details(hero_id)
        self.wall.choose(hero_id)
        if opening:
            self.details.show()
            self._arrange()
            self.layout().activate()
            # The pictures have found their new places only after this event.
            QTimer.singleShot(0, self.wall, lambda: self.wall.show_hero(hero_id))
            if not self.main.isVisible():
                self.details.close_button.setFocus()  # the pictures are out of view
            reveal(self.details)

    def _show_details(self, hero_id: str) -> None:
        seen, copies = self._seen, ()
        if self._imports is not None and hero_id in seen.proposals:
            try:
                copies = self._imports.hero_gear(self._profile_id, hero_id)
            except (sqlite3.Error, ValueError):
                log.warning("The gear of a hero could not be read", exc_info=True)
        league = None
        if self._settings is not None:
            try:
                league = load_rank(self._settings, self._profile_id).bracket
            except sqlite3.Error:
                pass  # the top players' figures then, and the line says whose
        entry = seen.roster.get(hero_id)
        played, origin = played_words(self._stats, league, hero_id,
                                      entry.speed if entry else None)
        self.details.show_hero(Known(
            self._heroes[hero_id], seen.roster.get(hero_id), seen.proposals.get(hero_id),
            seen.speeds.get(hero_id), copies, nicknames_of(self._names, hero_id),
            self._common.get(hero_id, ()), played, origin))

    def close_details(self, focus: bool = True) -> None:
        hero_id = self.details.known.hero.id if self.details.known else None
        self.details.hide()
        self._arrange()
        self.wall.choose(None)
        if focus and not self.wall.focus_hero(hero_id):
            self.search.setFocus()

    def _escape(self) -> None:
        if not self.details.isHidden():
            self.close_details()
        elif self.several_button.isChecked():
            self.several_button.setChecked(False)
        elif self.search.text():
            self.search.clear()

    def _open_first(self) -> None:
        """Enter in the search: the first hero it found."""
        shown = self.wall.shown() if self._views.currentWidget() is self.wall else []
        if shown:
            self.open_hero(shown[0])

    # Changing one hero

    def _change(self, change: Callable[[str], object]) -> None:
        hero_id = self.details.known.hero.id
        self._edited.add(hero_id)
        self._store(lambda: change(hero_id))

    def _set_readiness(self, level: Readiness | None) -> None:
        """Another readiness, a new hero, or None: the player does not own it."""
        entry, name = self.details.known.entry, self.details.known.hero.name
        if level is None and not self._sure(
                f"Take {name} out of your heroes?",
                "Its readiness" + (" and its speed are" if entry and entry.speed else " is")
                + " forgotten. Imported gear stays."):
            return
        self._change(lambda hero_id: self._repo.remove_hero(self._profile_id, hero_id)
                     if level is None else
                     self._repo.set_readiness(self._profile_id, hero_id, Readiness(level)))

    def _sure(self, question: str, words: str) -> bool:
        return QMessageBox.question(
            self, "Your heroes", f"{question}\n\n{words}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _store(self, change: Callable[[], object]) -> None:
        save(self, change)
        self._reread()
        self.refresh()  # undoes on screen a change that was not stored
        self.changed.emit()

    def _add_nickname(self, typed: str) -> None:
        name, hero = nicknames.tidy(typed), self.details.known.hero
        known = self._own.get(fold(name))
        if not name:
            self.details.say_nickname("Type the nickname first.")
        elif known is None and len(self._names) >= nicknames.MOST:
            self.details.say_nickname(f"{nicknames.MOST} nicknames are the most.")
        elif known not in (None, hero.id) and known in self._heroes:
            self.details.say_nickname(f"“{name}” already finds {self._heroes[known].name}. "
                                      "Remove it there first.")
        elif self._keep_names({other: meant for other, meant in self._names.items()
                               if fold(other) != fold(name)} | {name: hero.id}):
            self.details.say_nickname(f"“{name}” now finds {hero.name}.", done=True)

    def _remove_nickname(self, name: str) -> None:
        self.details.nickname.setFocus()  # the button pressed goes away
        if self._keep_names({other: meant for other, meant in self._names.items()
                             if other != name}):
            self.details.say_nickname(f"“{name}” was removed.")

    def _keep_names(self, names: dict[str, str]) -> bool:
        if self._settings is None or not save(
                self, lambda: nicknames.save(self._settings, self._profile_id, names)):
            return False
        self._read_names()
        self._show_details(self.details.known.hero.id)
        self.names_changed.emit()
        return True

    # Changing many

    def _add_heroes(self, on: bool) -> None:
        self._show_groups()
        if on:
            group = self.wall.groups[NOT_OWNED]
            if not group.head.fold.isChecked():
                group.head.fold.setChecked(True)
            self.wall.widget().layout().activate()
            self.wall.verticalScrollBar().setValue(group.box.y())
            self.search.setFocus()

    def _pick_several(self, on: bool) -> None:
        if on and not self.details.isHidden():
            self.close_details(focus=False)
        self.wall.pick_several(on)
        self.bar.setVisible(on)
        self.several_button.setText("Choosing…" if on else "Choose several")
        if on:
            self.wall.focus_hero(None)

    def _say_chosen(self) -> None:
        if not self._jobs:
            self.bar.say(len(self.wall.ticked))

    def _untick(self) -> None:
        self.wall.ticked.clear()
        self.wall.pick_several(True)

    def more_menu(self) -> QMenu:
        menu = QMenu(self)
        roster = self._seen.roster
        owned = [hero_id for hero_id in self.wall.ticked if hero_id in roster]
        for words, on in ((SET_ASIDE.replace(" it ", " them "), True),
                          ("I can use them again", False)):
            action = menu.addAction(words)
            action.setEnabled(any(roster[hero_id].unavailable is not on for hero_id in owned))
            action.triggered.connect(lambda _=False, value=on: self.set_aside_chosen(value))
        action = menu.addAction("I don't own them")
        action.setEnabled(bool(owned))
        action.triggered.connect(self.remove_chosen)
        return menu

    def _open_more(self) -> None:
        menu = self.more_menu()
        menu.exec(self.bar.more.mapToGlobal(self.bar.more.rect().bottomLeft()))
        menu.deleteLater()

    def _set_chosen(self, level: Readiness) -> None:
        roster = self._seen.roster
        self._change_many(
            [hero_id for hero_id in self.wall.ticked
             if hero_id not in roster or roster[hero_id].readiness is not level],
            lambda hero_id: self._repo.set_readiness(self._profile_id, hero_id, level),
            f"set to {STEPS[level]}")

    def set_aside_chosen(self, aside: bool) -> None:
        roster = self._seen.roster
        self._change_many(
            [hero_id for hero_id in self.wall.ticked
             if hero_id in roster and roster[hero_id].unavailable is not aside],
            lambda hero_id: self._repo.set_unavailable(self._profile_id, hero_id, aside),
            "unavailable for now" if aside else "back in use")

    def remove_chosen(self) -> None:
        owned = [hero_id for hero_id in self.wall.ticked if hero_id in self._seen.roster]
        many = "1 hero" if len(owned) == 1 else f"{len(owned)} heroes"
        if owned and self._sure(f"Take {many} out of your heroes?",
                                "Their readiness and speeds are forgotten. Imported gear stays."):
            self._change_many(owned, lambda hero_id: self._repo.remove_hero(
                self._profile_id, hero_id), "taken out")

    def _change_many(self, heroes: list[str], job: Callable[[str], object], words: str) -> None:
        """Hero by hero, a few at a time, so that the window goes on answering."""
        if self._jobs:
            return
        if not heroes:
            self.kept.emit("Nothing to change")
            return
        self._jobs, self._job = list(heroes), job
        many = "1 hero" if len(heroes) == 1 else f"{len(heroes)} heroes"
        self._job_words = f"{many} {words}"
        self.wall.setEnabled(False)
        self.bar.say(len(heroes), len(heroes))
        self._next_job.start()

    def _work(self, until_done: bool = False) -> None:
        started = time.perf_counter()
        while self._jobs and (until_done or time.perf_counter() - started < SLICE):
            hero_id = self._jobs[0]
            if not save(self, lambda: self._job(hero_id)):
                self._jobs.clear()  # those before it are stored; the page shows how it stands
                self._job_words = ""
                break
            self._jobs.pop(0)
        if self._jobs:
            self.bar.say(1, len(self._jobs))
            self._next_job.start()
            return
        self.wall.setEnabled(True)
        self.wall.ticked.clear()
        self._reread()
        self.refresh()
        self._say_chosen()
        self.changed.emit()
        if self.bar.isVisible() and QApplication.focusWidget() is None:
            self.bar.done.setFocus()  # the button that was pressed cannot be used now
        if self._job_words:
            self.kept.emit(self._job_words)

    def _finish_jobs(self) -> None:
        if self._jobs:
            self._next_job.stop()
            self._work(until_done=True)

    def finish(self) -> None:
        """Before the window closes: nothing chosen is lost, and nothing goes on loading."""
        self._finish_jobs()
        self._pool.waitForDone(2000)
        self.wall.figures.finish()

    # Shape

    @staticmethod
    def _quietly(widget: QWidget, change: Callable[[QWidget], object]) -> None:
        widget.blockSignals(True)
        change(widget)
        widget.blockSignals(False)

    def _arrange(self) -> None:
        wide, high = self.width(), self.height()
        shown = not self.details.isHidden()
        large = is_large(wide, high)
        now = wide, high, shown, self.font().pointSizeF()
        if now == self._form:
            return
        self._form = now
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        self.wall.set_large(large)
        margin = page_margin(wide)
        low = high < 700
        self._body.setContentsMargins(margin, 6 if low else 20, margin, 0 if low else 8)
        self.main.layout().setSpacing(8 if low else 12)
        as_title(self.title, 24 if low else TYPE["page"] if large or high >= 900 and wide >= 1200
                 else 30)
        beside, below = wide >= BESIDE and wide > high, high >= wide and wide >= UPRIGHT
        self.main.setVisible(not shown or beside or below)
        self._body.setDirection(QBoxLayout.Direction.TopToBottom if below
                                else QBoxLayout.Direction.LeftToRight)
        self.details.set_beside(below)
        room = wide - 2 * margin
        if beside:
            width = round(min(max(room * 0.36, 340), 560 if large else 480))
            self.details.setFixedWidth(width)
            self.details.setMaximumHeight(16_777_215)
            room -= width + 16 if shown else 0
        else:
            self.details.setMinimumWidth(0)
            self.details.setMaximumWidth(16_777_215)
            self.details.setMaximumHeight(round(high * 0.46) if below else 16_777_215)
        self._body.setStretch(0, 1)
        self._body.setStretch(1, 0 if beside else 1)
        # The buttons beside the title where they fit whole, else below it. Beside an open
        # hero without room for them, only the first stays: the others are about many heroes.
        self.title.ensurePolished()
        narrow, others = wide < 700, (self.add_button, self.several_button, self.list_button)
        self.add_button.setText("Add" if narrow else "Add heroes")
        self.list_button.setText("As a list" if narrow else "Show as a list")
        for button in others:
            button.setVisible(True)
        if beside and shown and (self.title.sizeHint().width()
                                 + self._actions.sizeHint().width() + 30 > room):
            for button in others:
                button.setVisible(False)
        needed = self.title.sizeHint().width() + self._actions.sizeHint().width() + 30
        fits = needed <= room
        self._top.setDirection(QBoxLayout.Direction.LeftToRight if fits
                               else QBoxLayout.Direction.TopToBottom)
        self._top.setSpacing(12 if fits else 6)
        self._top.setStretch(0, int(fits))
        self._top.setStretch(1, 0)
        self._actions.setMinimumWidth(self._actions.sizeHint().width() if fits else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def fit_density(self) -> None:
        self._form = ()
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._profile_id is not None:
            if self._outdated:
                self.show_profile(self._profile_id)
            else:
                self._look_at_file(heroes_state.read(self._settings, self._profile_id))
        self._form = ()
        self._arrange()
        QTimer.singleShot(0, self, self._take_keys)

    def _take_keys(self) -> None:
        """Typing finds heroes at once. Qt gave the keys to the first button only because it
        comes first; whoever goes through the pages with the arrow keys goes on there."""
        if self.isVisible() and QApplication.focusWidget() in (None, self, self.update_button):
            self.search.setFocus()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._finish_jobs()

    def keyPressEvent(self, event) -> None:
        """A letter typed among the pictures goes into the search."""
        letter = event.text()
        if letter and letter.isalpha() and not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.search.setFocus()
            self.search.setText(letter)
            return
        super().keyPressEvent(event)

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 360)

    def hasHeightForWidth(self) -> bool:
        """Its rows wrap, but the pictures give way for them: the window never has to grow."""
        return False

    # Carried over when new hero data builds the page anew

    def state(self) -> dict:
        known = self.details.known
        return {"search": self.search.text(), "typing": self.search.hasFocus(),
                "adding": self.add_button.isChecked(), "page": self.details.page,
                "hero": known.hero.id if known and not self.details.isHidden() else None,
                "place": self.wall.verticalScrollBar().value()}

    def restore(self, state: dict) -> None:
        self._quietly(self.add_button, lambda w: w.setChecked(state["adding"]))
        self.search.setText(state["search"])
        self._show_groups()
        if state["hero"] in self._heroes:
            self.open_hero(state["hero"])
            self.details.show_page(state["page"])
        self.wall.verticalScrollBar().setValue(state["place"])
        if state["typing"]:
            self.search.setFocus()

    def private(self) -> list[QWidget]:
        """The player's own words, which the picture of a bug report leaves out."""
        names, view = self.details.names, self.details.area.viewport()
        top = names.mapTo(self.details, names.rect().topLeft()).y()
        scrolled_in = top < view.height() and top + names.height() > 0
        return [names] if names.isVisible() and scrolled_in else []
