"""One hero on the Heroes page: how ready it is, its speed, its gear, its nicknames.

It shows and it asks; the page stores. Nothing here says more than the hero data, the last
import and the statistics on this PC do. What none of them knows is left out.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from itertools import groupby

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.account.model import AccountHero, GearPiece, Slot
from draftiqe7.account.readiness import Proposal
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.nicknames import LONGEST
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.skills.knows import knows
from draftiqe7.skills.reader import reading
from draftiqe7.ui.art import ArtLoader, cutout, element_colour, fade
from draftiqe7.ui.cards import sized
from draftiqe7.ui.controls import Button, colour, rounded
from draftiqe7.ui.gear_view import piece_words
from draftiqe7.ui.hero_panel import Description
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.motion import mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import RADIUS, retidy

SET_ASIDE = "I can't use it right now"
# The four steps in the words every other page uses; "Not owned" is a step of its own.
STEPS = {Readiness.READY: "Ready", Readiness.BUILT: "Built",
         Readiness.IN_PROGRESS: "In progress", Readiness.PLANNED: "Planned"}
TOP_SPEED = 999
MOST_NICKNAMES = 12  # shown for one hero
Copy = tuple[AccountHero, tuple[GearPiece, ...]]  # as the import has it


@dataclass(frozen=True)
class Known:
    """Everything the page read about the hero that is open."""

    hero: Hero
    entry: RosterEntry | None
    proposal: Proposal | None  # what the gear of the import says
    file_speed: int | None  # as the other program worked it out
    copies: tuple[Copy, ...]
    nicknames: tuple[str, ...]  # the player's own
    common: tuple[str, ...]  # that come with the app
    played: tuple[str, ...]  # from the statistics, in words
    origin: str  # whose matches those are, and until when


def understood(hero: Hero) -> str:
    """What the app reads from the skills of a hero: short words, each group with the sentence
    it comes from. What it does not understand is said as well."""
    lines = []
    for (slot, quote), group in groupby(knows(reading(hero)), key=lambda one: one[::2]):
        parts = list(group)
        words = "<br>".join(escape(part.text) for part in parts)
        lines.append(f"<p style='margin:6px 0'><b>{slot}.</b> {words}" + (
            f"<br><small style='color:{colour('muted').name()}'>{escape(quote)}</small></p>"
            if parts[0].read else "</p>"))
    return "".join(lines) or "The hero data has no skill texts for this hero."


class _Stage(QWidget):
    """The hero's artwork, dissolving into the panel. Just the ground until it is loaded."""

    def __init__(self, art: ArtLoader, pictures: HeroPictures) -> None:
        super().__init__()
        self._art, self._pictures = art, pictures
        self._hero: Hero | None = None
        self._made: tuple | None = None
        self._picture: QPixmap | None = None
        self.whole = False  # the whole figure instead of head and chest
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._soon = QTimer(self, singleShot=True, interval=60)
        self._soon.timeout.connect(self.update)
        art.ready.connect(lambda hero_id: self._hero and hero_id == self._hero.id
                          and self.update())

    def show_hero(self, hero: Hero) -> None:
        self._hero = hero
        self.setAccessibleName(f"Picture of {hero.name}")
        self.update()

    def set_whole(self, whole: bool) -> None:
        self.whole = whole
        self.update()

    def paintEvent(self, _event) -> None:
        if self._hero is None:
            return
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect())
        painter.setClipPath(rounded(box, RADIUS - 2))
        tint = element_colour(self._hero.element)
        glow = QLinearGradient(box.topLeft(), box.bottomLeft())
        glow.setColorAt(0, mix(colour("raised"), tint, 0.34))
        glow.setColorAt(0.55, mix(colour("raised"), tint, 0.16))
        glow.setColorAt(1, colour("surface"))
        painter.fillRect(box, glow)
        artwork = self._art.get(self._hero)
        if artwork is None:  # still on its way, or there is none
            side = min(112.0, box.height() * 0.7)
            self._pictures.icon(self._hero).paint(painter, QRectF(
                box.center().x() - side / 2, box.center().y() - side / 2, side, side).toRect())
            return
        ratio = self.devicePixelRatioF()
        now = self._hero.id, self.size(), ratio, self.whole
        if now != self._made:
            self._made = now
            self._picture = self._draw(artwork, ratio)
        painter.drawPixmap(0, 0, self._picture)

    def _draw(self, artwork, ratio: float) -> QPixmap:
        size = self.size()
        if self.whole:
            image = artwork.image.scaled(size * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
            picture = QPixmap(size * ratio)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            painter.drawImage((picture.width() - image.width()) // 2,
                              (picture.height() - image.height()) // 2, image)
            painter.end()
            picture.setDevicePixelRatio(ratio)
            return picture
        wide = min(size.width(), round(size.height() * 1.9))  # never the whole of a wide figure
        figure = cutout(artwork, QSize(wide, size.height()), 0.42, ratio)
        if artwork.figure.width() >= artwork.image.width() - 2 and wide < size.width():
            figure = fade(fade(figure, True), False)  # a picture with a ground of its own
        picture = QPixmap(size * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.drawPixmap(QPointF((size.width() - wide) / 2, 0), figure)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        ground = QLinearGradient(0, 0, 0, size.height())
        ground.setColorAt(0.7, Qt.GlobalColor.black)
        ground.setColorAt(1, Qt.GlobalColor.transparent)
        painter.fillRect(QRectF(0, 0, size.width(), size.height()), ground)
        painter.end()
        return picture


class _Speed(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()  # scrolling the panel must not change it


class _Piece(QWidget):
    """One slot: what it is, how far it is enhanced, and of which set."""

    def __init__(self, slot: Slot) -> None:
        super().__init__()
        self._slot, self._piece = slot, None
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def show_piece(self, piece: GearPiece | None) -> None:
        self._piece = piece
        words = [part.replace("\n", ", ") for part in piece_words(self._slot, piece) if part]
        self.setAccessibleName(". ".join(words))
        self.setToolTip("\n".join(piece_words(self._slot, piece)).strip())
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(92, round(self.fontMetrics().height() * 2.9) + 14)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        there = self._piece is not None
        painter.setPen(QPen(colour("accent_deep" if there else "border"), 1.2,
                            Qt.PenStyle.SolidLine if there else Qt.PenStyle.DashLine))
        painter.setBrush(colour("window"))
        painter.drawRoundedRect(box, 10, 10)
        set_name = (self._piece.gear_set or "Unknown set").capitalize() if there else ""
        lines = ((self._slot.capitalize(), "muted", 0),
                 (f"+{self._piece.enhance}" if there else "none",
                  "accent_hover" if there else "muted", 1), (set_name, "text", 0))
        high = self.fontMetrics().height()
        y = box.top() + 6
        for words, ink, more in lines:
            font = sized(self.font(), more, bool(more))
            painter.setFont(font)
            painter.setPen(colour(ink))
            painter.drawText(
                QRectF(box.left() + 5, y, box.width() - 10, high + 3),
                Qt.AlignmentFlag.AlignCenter, painter.fontMetrics().elidedText(
                    words, Qt.TextElideMode.ElideRight, round(box.width() - 10)))
            y += high * 0.96


def file_words(hero: AccountHero) -> str:
    """What else the import says about a hero. What it does not say is left out."""
    said = []
    if hero.artifact:
        level = "" if hero.artifact_level is None else f", level {hero.artifact_level}"
        said.append(f"Artifact: {hero.artifact}{level}")
    for name, value in (("Imprint", hero.imprint), ("Exclusive Equipment", hero.equipment_value),
                        ("Stars", hero.stars)):
        if value is not None:
            said.append(f"{name}: {value}")
    return "\n".join(said)


def _caption(words: str) -> QLabel:
    return QLabel(words, objectName="lineTitle")


class HeroDetails(QFrame):
    closed = Signal()
    readiness_chosen = Signal(object)  # a Readiness, or None: not owned
    speed_chosen = Signal(object)  # a number or None
    set_aside = Signal(bool)
    nickname_added = Signal(str)
    nickname_removed = Signal(str)
    meta_wanted = Signal()

    def __init__(self, catalog: HeroCatalog, art: ArtLoader, pictures: HeroPictures) -> None:
        super().__init__(objectName="heroPanel")
        self._catalog = catalog
        self.known: Known | None = None
        self._beside = False  # the picture beside the words
        self._filling = False

        self.stage = _Stage(art, pictures)
        self.close_button = Button(icon("close"), "", self, objectName="closePanel")
        self.close_button.setToolTip("Close (Esc)")
        self.close_button.setAccessibleName("Close hero details")
        self.close_button.clicked.connect(self.closed)

        self.name = wrapped(name="heroName")
        self.facts = wrapped(name="muted")

        self.steps: dict[Readiness, Button] = {}
        group = QButtonGroup(self)
        group.setExclusive(False)  # none is chosen for a hero who is not owned
        self._steps = QGridLayout()
        self._steps.setContentsMargins(0, 0, 0, 0)
        self._steps.setSpacing(6)
        for level, name in STEPS.items():
            button = Button(name, checkable=True)
            button.setAccessibleName(f"Readiness: {name}")
            button.clicked.connect(lambda _=False, one=level: self._step(one))
            group.addButton(button)
            self.steps[level] = button
        self.gear_words = wrapped(name="muted")
        self.use_gear = Button()
        self.use_gear.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.use_gear.clicked.connect(
            lambda: self.readiness_chosen.emit(self.known.proposal.readiness))

        self.speed = _Speed()
        self.speed.setRange(0, TOP_SPEED)
        self.speed.setSpecialValueText("-")  # 0 means not recorded
        self.speed.setKeyboardTracking(False)
        self.speed.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.speed.setMinimumWidth(92)
        self.speed.valueChanged.connect(lambda value: self.speed_chosen.emit(value or None))
        self.speed_words = wrapped(name="muted")
        speed = QHBoxLayout()
        speed.setSpacing(10)
        speed.addWidget(_caption("Speed"))
        speed.addWidget(self.speed)
        speed.addWidget(self.speed_words, 1)
        self.aside = QCheckBox(SET_ASIDE)
        self.aside.setToolTip("Not suggested until you take the tick away. Its readiness stays")
        self.aside.toggled.connect(self.set_aside)

        self.mine = QWidget()  # only for a hero the player owns
        mine = QVBoxLayout(self.mine)
        mine.setContentsMargins(0, 0, 0, 0)
        mine.setSpacing(8)
        mine.addLayout(speed)
        mine.addWidget(self.aside)

        self.gear = QWidget()
        gear = QVBoxLayout(self.gear)
        gear.setContentsMargins(0, 0, 0, 0)
        gear.setSpacing(6)
        self.gear_title = _caption("Gear")
        self.copy_button = Button()  # a hero can be in the file more than once
        self.copy_button.clicked.connect(self._next_copy)
        head = QHBoxLayout()
        head.addWidget(self.gear_title, 1)
        head.addWidget(self.copy_button)
        gear.addLayout(head)
        self._pieces = QGridLayout()
        self._pieces.setSpacing(6)
        self.pieces = {slot: _Piece(slot) for slot in Slot}
        gear.addLayout(self._pieces)
        self.file_words = wrapped(name="muted")
        gear.addWidget(self.file_words)
        self.all_gear = Button("Show main stats and substats", objectName="link")
        self.all_gear.setCheckable(True)
        self.all_gear.toggled.connect(self._show_stats)
        gear.addWidget(self.all_gear, 0, Qt.AlignmentFlag.AlignLeft)
        self.stats = QWidget()
        self._stats = QGridLayout(self.stats)
        self._stats.setContentsMargins(0, 0, 0, 0)
        self._stats.setHorizontalSpacing(14)
        self._stats.setVerticalSpacing(8)
        self._stats.setColumnStretch(1, 1)
        self.stats.hide()
        gear.addWidget(self.stats)

        self.played = QWidget()
        played = QVBoxLayout(self.played)
        played.setContentsMargins(0, 0, 0, 0)
        played.setSpacing(4)
        played.addWidget(_caption("How it is played"))
        self.played_words, self.played_origin = wrapped(), wrapped(name="muted")
        played.addWidget(self.played_words)
        played.addWidget(self.played_origin)
        self.meta_button = Button("Counters and synergies", objectName="link")
        self.meta_button.setToolTip("What the library says about this hero, under Meta")
        self.meta_button.clicked.connect(self.meta_wanted)

        self.pages: dict[str, Button] = {}
        for title, tip in (("Skills", "All skills with their effects"),
                           ("Build", "Stats, Exclusive Equipment, Memory Imprint, awakenings"),
                           ("About", "Where each fact comes from"),
                           ("Portrait", "The whole picture")):
            button = Button(title, checkable=True)
            button.setToolTip(tip)
            button.clicked.connect(lambda on, one=title: self.show_page(one if on else None))
            self.pages[title] = button
        self.text = QLabel(objectName="heroText")
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.text.setSizePolicy(policy)
        self.text.hide()
        self.understands = Button("What the app understands of it", objectName="link")
        self.understands.setCheckable(True)
        self.understands.setToolTip("What the advice reads from these skills, and what it does "
                                    "not understand yet")
        self.understands.toggled.connect(self._fill_page)
        self.understands.hide()
        self.understood = QLabel(objectName="heroText")
        self.understood.setTextFormat(Qt.TextFormat.RichText)
        self.understood.setWordWrap(True)
        self.understood.setSizePolicy(policy)
        self.understood.hide()
        self.whole = _Stage(art, pictures)
        self.whole.set_whole(True)
        self.whole.setFixedHeight(460)
        self.whole.hide()
        self.page: str | None = None

        self.names = QWidget()
        names = QVBoxLayout(self.names)
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(6)
        names.addWidget(_caption("Nicknames"))
        self._name_row = QVBoxLayout()
        self._name_row.setContentsMargins(0, 0, 0, 0)
        names.addLayout(self._name_row)
        self.common = wrapped(name="muted")
        names.addWidget(self.common)
        self.nickname = QLineEdit(placeholderText="Your name for it")
        self.nickname.setMaxLength(LONGEST)
        self.nickname.setAccessibleName("A nickname of your own for this hero")
        self.nickname.returnPressed.connect(self._add_nickname)
        self.nickname.setMinimumWidth(110)
        self.add_nickname = Button(icon("add"), "Add")
        self.add_nickname.clicked.connect(self._add_nickname)
        entry = QHBoxLayout()
        entry.setSpacing(8)
        entry.addWidget(self.nickname, 1)
        entry.addWidget(self.add_nickname)
        names.addLayout(entry)
        self.name_said = wrapped(name="muted")
        self.name_said.hide()
        names.addWidget(self.name_said)

        self.not_owned = Button("I don't own this hero", objectName="link")
        self.not_owned.clicked.connect(lambda: self.readiness_chosen.emit(None))

        words = QWidget(objectName="scrollBody")
        column = QVBoxLayout(words)
        column.setContentsMargins(16, 8, 14, 16)
        column.setSpacing(12)
        title = QVBoxLayout()
        title.setSpacing(0)
        title.addWidget(self.name)
        title.addWidget(self.facts)
        column.addLayout(title)
        column.addLayout(self._steps)
        ready = QHBoxLayout()
        ready.setSpacing(10)
        ready.addWidget(self.gear_words, 1)
        ready.addWidget(self.use_gear)
        column.addLayout(ready)
        for part in (self.mine, self.gear, self.played):
            column.addWidget(part)
        column.addWidget(row_of(*self.pages.values(), self.meta_button, gap=6))
        column.addWidget(self.text)
        column.addWidget(self.understands, 0, Qt.AlignmentFlag.AlignLeft)
        for part in (self.understood, self.whole, self.names):
            column.addWidget(part)
        column.addWidget(self.not_owned, 0, Qt.AlignmentFlag.AlignLeft)
        column.addStretch(1)
        self._words = words
        self._inside = QWidget(objectName="scrollBody")
        self._parts = QVBoxLayout(self._inside)  # the picture above scrolls with the words
        self._parts.setContentsMargins(0, 0, 0, 0)
        self._parts.setSpacing(0)
        self._parts.addWidget(words)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(self._inside)
        self._order = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._order.setContentsMargins(2, 2, 2, 2)
        self._order.setSpacing(0)
        self._order.addWidget(self.area, 58)
        self._parts.insertWidget(0, self.stage)
        self._columns = 0
        self._stats_of: tuple | None = None
        self.copy = 0
        self._fit()
        retidy(self)

    # What the player does

    def _step(self, level: Readiness) -> None:
        entry = self.known.entry
        if entry is not None and entry.readiness is level:
            self.steps[level].setChecked(True)  # a tap on it again changes nothing
        else:
            self.readiness_chosen.emit(level)

    def _add_nickname(self) -> None:
        self.nickname_added.emit(self.nickname.text())

    def say_nickname(self, words: str, done: bool = False) -> None:
        """What became of the nickname that was typed."""
        self.name_said.setText(words)
        self.name_said.setVisible(bool(words))
        if done:
            self.nickname.clear()

    def _next_copy(self) -> None:
        self.copy = (self.copy + 1) % max(1, len(self.known.copies))
        self._show_gear()

    def show_page(self, title: str | None) -> None:
        """Skills, build, sources or the whole picture; None closes them again."""
        self.page = title
        for name, button in self.pages.items():
            button.setChecked(name == title)
        self._fill_page()

    def _fill_page(self) -> None:
        title, known = self.page, self.known
        self.whole.setVisible(title == "Portrait")
        self.text.setVisible(title in ("Skills", "Build", "About"))
        self.understands.setVisible(title == "Skills")
        shown = title == "Skills" and self.understands.isChecked()
        self.understood.setVisible(shown)
        if known is None or title is None:
            return
        if title == "Portrait":
            self.whole.show_hero(known.hero)
            return
        text = Description(known.hero, self._catalog)
        self.text.setText({"Skills": text.skills, "Build": text.build,
                           "About": text.about}[title]())
        self.text.setAccessibleName(f"{title} of {known.hero.name}")
        if shown:  # read only when somebody wants to see it
            self.understood.setText(understood(known.hero))
            self.understood.setAccessibleName(
                f"What the app understands of the skills of {known.hero.name}")

    # Showing it

    def show_hero(self, known: Known) -> None:
        other = self.known is None or self.known.hero.id != known.hero.id
        self.known, self._filling = known, True
        hero, entry, proposal = known.hero, known.entry, known.proposal
        if other:
            self.copy = 0
            self.nickname.clear()
            self.say_nickname("")
            self.stage.show_hero(hero)
            self.name.setText(hero.name)
            facts = [hero.element or "Unknown element", hero.hero_class or "Unknown class"]
            if hero.rarity:
                facts.append(f"{hero.rarity}★")
            self.facts.setText("  ·  ".join(facts) + (
                "" if self._catalog.data_ready else "\nInvented sample data, not Epic Seven data"))
            self.area.verticalScrollBar().setValue(0)
            self._fill_page()
        for level, button in self.steps.items():
            button.setChecked(entry is not None and entry.readiness is level)
        self._show_proposal(entry, proposal)
        self.mine.setVisible(entry is not None)
        self.not_owned.setVisible(entry is not None)
        for control in (self.speed, self.aside):
            control.blockSignals(True)
        self.speed.setValue((entry.speed or 0) if entry else 0)
        self.speed.setAccessibleName(f"Speed of {hero.name}")
        self.aside.setChecked(bool(entry and entry.unavailable))
        for control in (self.speed, self.aside):
            control.blockSignals(False)
        self.speed_words.setText(self._about_speed())
        self.gear.setVisible(bool(known.copies))
        self._show_gear()
        self.played.setVisible(bool(known.played))
        self.played_words.setText("\n".join(known.played))
        self.played_origin.setText(known.origin)
        self._show_names()
        self._filling = False

    def _show_proposal(self, entry: RosterEntry | None, proposal: Proposal | None) -> None:
        differs = bool(entry and proposal and entry.readiness is not proposal.readiness)
        words = ""
        if entry is None:
            words = "Not among your heroes. Tap how ready it is to add it."
        elif proposal is not None:
            words = f"Gear: {proposal.reason}." if proposal.geared else "No gear."
            if differs:
                words += f" It suggests {STEPS[proposal.readiness]}."
        self.gear_words.setText(words)
        self.gear_words.setVisible(bool(words))
        self.use_gear.setVisible(differs)
        if differs:
            self.use_gear.setText(f"Set {STEPS[proposal.readiness]}")

    def _about_speed(self) -> str:
        known, said = self.known, ""
        speed = known.entry.speed if known.entry else None
        base = dict(known.hero.stats or ()).get("Speed")
        if known.file_speed is not None and known.file_speed != speed:
            said = f"The import says {known.file_speed}"
        elif speed is None and known.proposal and not known.proposal.geared and base is not None:
            said = f"{base:.0f} without gear"
        return said

    def _show_gear(self) -> None:
        copies = self.known.copies
        if not copies:
            return
        self.copy = min(self.copy, len(copies) - 1)
        hero, worn = copies[self.copy]
        self.copy_button.setVisible(len(copies) > 1)
        self.copy_button.setText(f"Copy {self.copy + 1} of {len(copies)}")
        self.copy_button.setToolTip("Show the next copy of this hero")
        by_slot = {piece.slot: piece for piece in worn}
        for slot, tile in self.pieces.items():
            tile.show_piece(by_slot.get(slot))
        words = file_words(hero)
        self.file_words.setText(words)
        self.file_words.setVisible(bool(words))
        self.all_gear.setVisible(bool(worn))
        self._show_stats(self.all_gear.isChecked() and bool(worn))

    def _show_stats(self, shown: bool) -> None:
        self.stats.setVisible(shown)
        self.all_gear.setText(
            "Hide main stats and substats" if shown else "Show main stats and substats")
        now = self.known.copies[self.copy] if self.known and self.known.copies else None
        if not shown or now is None or now == self._stats_of:
            return
        self._stats_of = now
        while self._stats.count():
            old = self._stats.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        for row, piece in enumerate(now[1]):
            name, gear_set, main, substats = piece_words(piece.slot, piece)
            left = wrapped(f"{name}\n{gear_set}", "muted")
            left.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Minimum)
            left.setWordWrap(False)
            self._stats.addWidget(left, row, 0, Qt.AlignmentFlag.AlignTop)
            right = wrapped(f"{main}\n" + ", ".join(substats.split("\n")))
            right.setAlignment(Qt.AlignmentFlag.AlignTop)
            self._stats.addWidget(right, row, 1)

    def _show_names(self) -> None:
        while self._name_row.count():
            old = self._name_row.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        chips = []
        for name in self.known.nicknames[:MOST_NICKNAMES]:
            chip = Button(icon("close", "muted"), name)
            chip.setAccessibleName(f"Remove the nickname {name}")
            chip.setToolTip("Tap to remove it")
            chip.clicked.connect(lambda _=False, one=name: self.nickname_removed.emit(one))
            chips.append(chip)
        self.name_chips = chips
        if chips:
            self._name_row.addWidget(row_of(*chips, gap=6))
        self.common.setVisible(bool(self.known.common))
        self.common.setText(f"Also found as: {', '.join(self.known.common)}")

    # Shape

    def set_beside(self, beside: bool) -> None:
        """The picture beside the words, for a low and wide place under the list."""
        if beside == self._beside:
            return
        self._beside = beside
        self.stage.setParent(None)
        if beside:
            self.stage.setMinimumHeight(0)
            self.stage.setMaximumHeight(16_777_215)
            self._order.insertWidget(0, self.stage, 42)
            self._order.setAlignment(self.stage, Qt.AlignmentFlag(0))
        else:
            self._parts.insertWidget(0, self.stage)
        self.stage.show()
        self._fit()

    def _fit(self) -> None:
        room = self.width()
        words = room * 0.58 if self._beside else room
        if not self._beside:
            high = self.height()
            self.stage.setFixedHeight(round(max(120, min(high * 0.32, words * 0.62, 330))))
        metrics = self.fontMetrics()
        four = sum(metrics.horizontalAdvance(name) + 34 for name in STEPS.values()) + 18
        columns = 4 if words - 34 >= four else 2
        if columns != self._columns:
            self._columns = columns
            for place, button in enumerate(self.steps.values()):
                self._steps.addWidget(button, place // columns, place % columns)
            for column in range(4):
                self._steps.setColumnStretch(column, int(column < columns))
        each = metrics.horizontalAdvance("Destruction") + 18  # the longest name of a set
        across = next((n for n in (6, 3) if words - 34 >= n * each), 2)
        for place, tile in enumerate(self.pieces.values()):
            self._pieces.addWidget(tile, place // across, place % across)
        size = self.close_button.sizeHint()
        side = max(34, size.height())
        self.close_button.setFixedSize(side, side)
        self.close_button.move(room - side - (20 if self._beside else 16), 10)
        self.close_button.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def fit_density(self) -> None:
        self._fit()

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 200)

    def all_text(self) -> str:
        """Everything that can be read here now, for tests."""
        return "\n".join(label.text() for label in self.findChildren(QLabel)
                         if label.isVisibleTo(self))


def nicknames_of(names: Mapping[str, str], hero_id: str) -> tuple[str, ...]:
    return tuple(sorted(name for name, hero in names.items() if hero == hero_id))
