"""The statistics screen: how others play, always with whose matches and how many.

The league is chosen by hand. Figures of one group never fill in for another: where a
league has none, the page says so. Nothing here recommends a hero; a high pick rate is
popularity, not strength.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from enum import Enum
from functools import partial

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QKeySequence, QLinearGradient, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import HeroIndex
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.stats import (
    LEAGUES,
    TOP,
    Age,
    Figure,
    HeroStats,
    Measure,
    Origin,
    PairStats,
    RankChoice,
    Scope,
    StatsBook,
    group_name,
)
from draftiqe7.stats.book import MIN_GAMES, MIN_TOGETHER
from draftiqe7.ui.art import ArtLoader, element_colour
from draftiqe7.ui.cards import paint_figure, shade, sized, write
from draftiqe7.ui.charts import (
    ChartPanel,
    KeyFigures,
    Point,
    Ranking,
    Row,
    ZONE_NOTE,
    TimeLine,
    day_text,
    looked_text,
    percent,
    period_text,
    span_text,
)
from draftiqe7.ui.compare import Compare
from draftiqe7.ui.controls import Button, Empty, NoticeArea, colour, rounded
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import GAP, PAGE, RADIUS, is_large, title_font

NAMES = {Measure.PICK: "Most picked", Measure.PREBAN: "Most pre-banned",
         Measure.FIRST: "Most often the first pick", Measure.WIN: "Highest win rate",
         Measure.BAN: "Most often banned after a pick"}
SHORT = {Measure.PICK: "Picked", Measure.PREBAN: "Pre-banned", Measure.FIRST: "First pick",
         Measure.WIN: "Win rate", Measure.BAN: "Banned after a pick"}
ANY_PICK, FIRST_PICK, SECOND_PICK = "any", "first", "second"
SHORT_LIST = 5
LOW = 830  # below this height the filters fold away, so that the figures keep their room
MOST_PAIRS = 12  # a panel shows this many partners and opponents
_UNRANKED = ("Not ranked: Smilegate gives no number of matches, so a hero with a handful of lucky "
             "ones could come first. The rates of a single hero are in its details.")
_POINTS = "usualPoints"  # the text size of a part before it was enlarged


class Shape(Enum):
    """The window decides, not the player."""

    SMALL = "small"
    STANDARD = "standard"
    WIDE = "wide"
    VERY_WIDE = "very wide"
    PORTRAIT = "portrait"


def shape_of(size: QSize) -> Shape:
    if size.height() > size.width() * 1.1:
        return Shape.PORTRAIT
    for shape, least in ((Shape.VERY_WIDE, 2500), (Shape.WIDE, 1650), (Shape.STANDARD, 1180)):
        if size.width() >= least:
            return shape
    return Shape.SMALL


def matches_text(sample: int | None) -> str:
    return "matches not published" if sample is None else f"{sample:,} matches"


def scope_text(origin: Origin) -> str:
    """Whose matches, when, how many, from where. Below every chart."""
    return " · ".join((
        origin.players, f"{origin.season}, {_span(origin)}",
        "number of matches not published" if origin.battles is None
        else f"{origin.battles:,} matches", origin.source_name))


def _span(origin: Origin) -> str:
    return span_text(origin.since, origin.until, origin.stamp, origin.battles is not None)


def figure_text(figure: Figure) -> str:
    """The exact value with its sample and interval, or that they are unknown."""
    if figure.sample is None:
        return f"{percent(figure.value)}, number of matches not published"
    low, high = figure.interval
    return (f"{percent(figure.value)} of {figure.sample:,}, "
            f"95% range {percent(low)} to {percent(high)}")


def _short(figure: Figure) -> str:
    return percent(figure.value) + (f" of {figure.sample:,}" if figure.sample else "")


class _Combo(QComboBox):
    """Never asks for much width, and ignores the wheel, so scrolling changes nothing."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def wheelEvent(self, event) -> None:
        event.ignore()

    def fill(self, entries: Sequence[tuple[str, object]], chosen: object) -> None:
        """Without telling anybody. An unknown choice becomes the first entry."""
        self.blockSignals(True)
        self.clear()
        for text, value in entries:
            self.addItem(text, value)
        self.setCurrentIndex(max(0, self.findData(chosen)))
        self.blockSignals(False)


class _Cells(QWidget):
    """Controls in as many equal columns as fit, so that a row never widens the page."""

    LEAST = 170

    def __init__(self, cells: Sequence[tuple[str, QWidget]]) -> None:
        super().__init__()
        self._cells = []
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(8)
        self._columns = 0
        for caption, control in cells:
            cell = QWidget()
            column = QVBoxLayout(cell)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(3)
            label = QLabel(caption, objectName="caption")
            label.setBuddy(control)
            label.setMinimumWidth(10)
            column.addWidget(label)
            column.addWidget(control)
            self._cells.append(cell)
        self._place(2)

    def _place(self, columns: int) -> None:
        if columns == self._columns:
            return
        for cell in self._cells:
            self._grid.removeWidget(cell)
        for column in range(max(columns, self._columns)):
            self._grid.setColumnStretch(column, int(column < columns))
        for index, cell in enumerate(self._cells):
            self._grid.addWidget(cell, index // columns, index % columns)
        self._columns = columns

    def minimumSizeHint(self) -> QSize:
        return QSize(self.LEAST, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        least = max(self.LEAST, *(cell.minimumSizeHint().width() for cell in self._cells))
        fit = max(1, min(len(self._cells), (self.width() + 8) // (least + 8)))
        self._place(fit)


class _Columns(QWidget):
    """Panels in one to four columns, each next one put where there is most room."""

    LEAST = 330

    def __init__(self, panels: Sequence[QFrame], most: int = 4) -> None:
        super().__init__(objectName="scrollBody")
        self._panels, self._most = list(panels), most
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(GAP)
        self._lines: list[QVBoxLayout] = []
        for panel in self._panels:
            panel.setParent(self)  # else showing one would open a window of its own
        self.columns = 0

    def minimumSizeHint(self) -> QSize:
        return QSize(260, super().minimumSizeHint().height())

    def arrange(self, again: bool = False) -> None:
        least = max(self.LEAST, self.fontMetrics().averageCharWidth() * 44)
        shown = [panel for panel in self._panels if not panel.isHidden()]
        columns = max(1, min(self._most, len(shown), (self.width() + GAP) // (least + GAP)))
        if columns == self.columns and not again:
            return
        self.columns = columns
        for line in self._lines:
            while line.count():
                line.takeAt(0)
            self._row.removeItem(line)
            line.deleteLater()
        self._lines = [QVBoxLayout() for _ in range(columns)]
        heights = [0] * columns
        for line in self._lines:
            line.setSpacing(GAP)
            self._row.addLayout(line, 1)
        for panel in shown:
            place = heights.index(min(heights))
            self._lines[place].addWidget(panel)
            heights[place] += panel.sizeHint().height()
        for line in self._lines:
            line.addStretch()
        # Tab goes through the panels in the order of their meaning, not of the columns.
        charts = [panel.chart for panel in self._panels if isinstance(panel, ChartPanel)]
        for a, b in zip(charts, charts[1:], strict=False):
            QWidget.setTabOrder(a, b)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.arrange()


def _scrolling(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    area.viewport().setAutoFillBackground(False)
    return area


def _bring_into_view(area: QScrollArea, chart: QWidget, place: QRect) -> None:
    """Follow the keyboard along a chart that is higher than the window."""
    spot = QRect(chart.mapTo(area.widget(), place.topLeft()), place.size())
    area.ensureVisible(spot.center().x(), spot.top(), 0, 8)
    area.ensureVisible(spot.center().x(), spot.bottom(), 0, 8)


class _Choices(QScrollArea):
    """The filters. As high as they need where there is room, else scrolled."""

    def __init__(self, rows: Sequence[QWidget]) -> None:
        super().__init__()
        holder = QWidget(objectName="scrollBody")
        self._column = QVBoxLayout(holder)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(8)
        for row in rows:
            self._column.addWidget(row)
        self.setWidget(holder)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.viewport().setAutoFillBackground(False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        holder.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == event.Type.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, event)

    def sizeHint(self) -> QSize:
        return QSize(400, self._column.sizeHint().height() + 2)

    def minimumSizeHint(self) -> QSize:
        return QSize(200, self._column.itemAt(0).widget().sizeHint().height() // 2 + 34)

    def focusNextPrevChild(self, forward: bool) -> bool:
        moved = super().focusNextPrevChild(forward)
        if (now := self.focusWidget()) is not None:
            self.ensureWidgetVisible(now)
        return moved


class HeroBanner(QWidget):
    """The hero on show: artwork, name and what kind of hero it is."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader | None) -> None:
        super().__init__()
        self.pictures, self._art = pictures, art
        self._hero: Hero | None = None
        self._name = ""
        self._cut: dict = {}
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if art is not None:
            art.ready.connect(self._art_ready)

    def sizeHint(self) -> QSize:
        return QSize(300, max(150, round(QFontMetricsF(self.font()).height() * 9)))

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.sizeHint().height())

    def show_hero(self, hero: Hero | None, name: str) -> None:
        self._hero, self._name = hero, name
        self._cut.clear()
        self.setAccessibleName(f"{name}. {self._kind()}")
        self.update()

    def _kind(self) -> str:
        hero = self._hero
        if hero is None:
            return "Not in the installed hero data yet"
        return f"{hero.element or 'Unknown element'} · {hero.hero_class or 'Unknown class'}"

    def _art_ready(self, hero_id: str) -> None:
        if self._hero is not None and self._hero.id == hero_id:
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS)
        painter.setClipPath(shape)
        painter.fillRect(box, colour("raised"))
        if self._hero is not None:
            if len(self._cut) > 3:  # sizes passed through while the window was dragged
                self._cut.clear()
            stage = QRectF(box)
            stage.setLeft(box.right() - min(box.width() * 0.6, 360))
            if self._art is not None:
                paint_figure(painter, stage, self._hero, self._art, self.pictures, 0.5,
                             self.devicePixelRatioF(), self._cut)
            soft = QLinearGradient(stage.topLeft(), stage.topRight())
            soft.setColorAt(0, colour("raised"))
            soft.setColorAt(0.45, colour("raised", 0))
            painter.fillRect(stage, soft)
        big, small = title_font(self.font().pointSizeF() + 7), sized(self.font(), 0)
        line = QFontMetricsF(small).height()
        top = box.bottom() - QFontMetricsF(big).height() - line - 14
        shade(painter, box, top - 44)
        words = QRectF(box.left() + 14, top, box.width() - 28, box.height())
        words.setTop(write(painter, words, self._name, big, colour("accent_hover")))
        if self._hero is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(element_colour(self._hero.element))
            painter.drawEllipse(QRectF(words.left(), words.top() + line / 2 - 4, 8, 8))
            words.setLeft(words.left() + 14)
        write(painter, words, self._kind(), small, colour("text"))
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(colour("border_strong"), 1))
        painter.drawPath(shape)


class StatsPage(QWidget):
    rank_changed = Signal(object)  # a RankChoice, to be stored with stats.save_rank
    update_wanted = Signal()  # the player asks for newer figures
    hero_wanted = Signal(str)  # who beats this one: the page Meta answers that

    def __init__(self, book: StatsBook, catalog: HeroCatalog, pictures: HeroPictures,
                 art: ArtLoader | None = None,
                 remember: Callable[[dict[str, str]], None] = lambda filters: None) -> None:
        """remember is called with the filters after each change; see show_profile."""
        super().__init__()
        self._book, self._pictures, self._remember = book, pictures, remember
        self._rank = RankChoice()
        self._hero_id: str | None = None
        self._shown_hero = ""  # on wide pages somebody is always on show
        self._shape: Shape | None = None
        self._large = False
        self._stale = True
        self._build_controls()
        self._build_charts(art)
        self._build_layout()
        self._use(catalog)
        self._fill_choices()

    # Building

    def _build_controls(self) -> None:
        self.league = _Combo("Whose matches")
        self.season = _Combo("Season")
        self.side = _Combo("First or second pick")
        self.side.fill([("Any pick", ANY_PICK), ("The first pick of the match", FIRST_PICK),
                        ("Second pick", SECOND_PICK)], ANY_PICK)
        self.measure = _Combo("Order of the list")
        self.measure.fill([(NAMES[m], m.value) for m in
                           (Measure.PICK, Measure.PREBAN, Measure.WIN, Measure.BAN)], None)
        self.season.currentIndexChanged.connect(self._filters_changed)
        self.league.currentIndexChanged.connect(self._filters_changed)
        self.side.currentIndexChanged.connect(self._filters_changed)
        self.measure.currentIndexChanged.connect(self._filters_changed)
        self.search = QLineEdit(placeholderText="Find a hero")
        self.search.setAccessibleName("Find a hero in the list")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(80)
        self.search.textChanged.connect(self._fill_list)

        self.mine, self.target, self.compare = (
            _Combo("Your league now, entered by hand"), _Combo("The league you want to reach"),
            _Combo("Whose statistics to compare with and to use for advice"))
        for box in (self.mine, self.target, self.compare):
            box.currentIndexChanged.connect(self._rank_edited)
        self.found = QLabel(objectName="muted")
        self.found.setWordWrap(True)
        self.filters = _Cells([("WHOSE MATCHES", self.league), ("SEASON", self.season),
                               ("FIRST OR SECOND PICK", self.side), ("ORDER", self.measure)])
        self.ranks = _Cells([("YOUR LEAGUE", self.mine), ("AIMING FOR", self.target),
                             ("COMPARE WITH", self.compare),
                             ("FOUND IN YOUR ACCOUNT", self.found)])
        self.fold = Button("Filters and league")
        self.fold.setCheckable(True)
        self.fold.toggled.connect(lambda _: self._show_fold())
        self.clear = Button("Clear filters")
        self.clear.clicked.connect(self.clear_filters)
        self.now = QLabel()
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        self.now.setWordWrap(True)
        self.notice = NoticeArea()
        self.notice.hide()
        self.update_button = Button("Check for updates")
        self.update_button.clicked.connect(self.update_wanted)
        self.back = Button("Back to the overview")
        self.back.clicked.connect(lambda: self.show_hero(None))
        self.who_beats = Button("Who beats this hero?", objectName="link")
        self.who_beats.clicked.connect(lambda: self.hero_wanted.emit(self._shown_hero))

    def _build_charts(self, art: ArtLoader | None) -> None:
        self.figures = KeyFigures("Overview")
        self.list = ChartPanel(Ranking("Heroes", numbered=True, whole=True), scrolls=True)
        self.list.chart.chosen.connect(self.show_hero)
        self.lists = {m: ChartPanel(Ranking(NAMES[m], 0.5 if m is Measure.WIN else None, whole=True))
                      for m in (Measure.PICK, Measure.PREBAN, Measure.FIRST, Measure.WIN,
                                Measure.BAN)}
        self.changed = ChartPanel(Ranking("Biggest changes in pick rate"), lines=3)
        for panel in (*self.lists.values(), self.changed):
            panel.chart.chosen.connect(self.show_hero)
        self.overview = _Columns([*self.lists.values(), self.changed])

        self.banner = HeroBanner(self._pictures, art)
        self.hero_figures = KeyFigures("This hero")
        self.hero_note = QLabel(objectName="muted")
        self.hero_note.setWordWrap(True)
        self.hero_note.setTextFormat(Qt.TextFormat.PlainText)
        self.pick_trend = ChartPanel(TimeLine("Pick rate over time"))
        self.win_trend = ChartPanel(TimeLine("Win rate over time"))
        self.preban_trend = ChartPanel(TimeLine("Pre-bans over time"))
        self.ban_trend = ChartPanel(TimeLine("Bans after a pick over time"))
        self.partners = ChartPanel(Ranking("Won together with", 0.5), lines=3)
        self.enemies = ChartPanel(Ranking("Won against", 0.5), lines=3)
        self.good_with = ChartPanel(Ranking("Named as good partners"))
        self.weak_against = ChartPanel(Ranking("Named as weak against"))
        for panel in (self.partners, self.enemies, self.good_with, self.weak_against):
            panel.chart.chosen.connect(self.show_hero)
        self.sets = ChartPanel(Ranking("Sets worn", clickable=False, whole=True))
        self.artifacts = ChartPanel(Ranking("Artifacts worn", clickable=False, whole=True))
        self._details = [self.enemies, self.partners, self.weak_against, self.good_with,
                         self.sets, self.artifacts, self.win_trend, self.pick_trend,
                         self.preban_trend, self.ban_trend]
        other = _Combo("The hero to compare with")
        other.setMaxVisibleItems(16)
        self.compare_heroes = Compare(other, self._name)
        self.compare_heroes.changed.connect(lambda: self.detail.arrange(again=True))
        self.detail = _Columns([*self._details[:2], self.compare_heroes, *self._details[2:]])

    def _build_layout(self) -> None:
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.now, 1)
        for button in (self.clear, self.fold):
            top.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        self.hero_box = QWidget(objectName="scrollBody")
        column = QVBoxLayout(self.hero_box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(GAP)
        column.addWidget(row_of(self.back, self.who_beats, gap=16))
        for part in (self.banner, self.hero_figures, self.hero_note, self.detail):
            column.addWidget(part)
        column.addStretch()
        self.overview_area, self.hero_area = _scrolling(self.overview), _scrolling(self.hero_box)
        for area, panels in ((self.overview_area, (*self.lists.values(), self.changed)),
                             (self.hero_area, self._details)):
            for panel in panels:
                panel.chart.look.connect(partial(_bring_into_view, area, panel.chart))
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(lambda: self.show_hero(None))
        self.list_box = QWidget()
        side = QVBoxLayout(self.list_box)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(8)
        side.addWidget(self.search)
        side.addWidget(self.list, 1)

        self.empty = Empty("info")
        self.empty.setFixedHeight(280)
        self.empty_box = QWidget()
        middle = QVBoxLayout(self.empty_box)
        middle.setContentsMargins(0, 0, 0, 0)
        middle.addStretch(1)
        middle.addWidget(self.empty)
        middle.addWidget(self.update_button, 0, Qt.AlignmentFlag.AlignHCenter)
        middle.addStretch(2)

        self.body = QWidget()
        for part in (self.list_box, self.overview_area, self.hero_area):
            part.setParent(self.body)
        self._grid = QGridLayout(self.body)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self.inside = QWidget()
        page = QVBoxLayout(self.inside)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(GAP)
        page.addLayout(top)
        self.choices = _Choices([self.filters, self.ranks])
        self.choices.hide()  # until the shape of the window is known
        page.addWidget(self.choices)
        page.addWidget(self.notice)
        page.addWidget(self.figures)
        page.addWidget(self.body, 1)
        page.addWidget(self.empty_box, 1)
        outer = QHBoxLayout(self)  # keeps the page together in the middle of a very wide window
        outer.setContentsMargins(*PAGE)
        outer.addStretch(1)
        outer.addWidget(self.inside, 1000)
        outer.addStretch(1)

    # What the window uses

    def show_profile(self, rank: RankChoice, filters: Mapping[str, str] | None = None) -> None:
        """The stored choices of a profile. Whatever is unknown in them is ignored."""
        filters = filters if isinstance(filters, Mapping) else {}
        self._rank = rank
        self._fill_choices(filters.get("group"), filters.get("season"))
        for box, key in ((self.side, "side"), (self.measure, "measure")):
            box.blockSignals(True)
            box.setCurrentIndex(max(0, box.findData(filters.get(key))))
            box.blockSignals(False)
        self._changed()

    def use_catalog(self, catalog: HeroCatalog, pictures: HeroPictures | None = None) -> None:
        """New hero data, without a restart."""
        if pictures is not None:
            self._pictures = self.banner.pictures = pictures
        self._use(catalog)
        self._changed()

    def refresh(self) -> None:
        """After an update: read the figures again. What is chosen stays chosen."""
        self._book.reload()
        self._fill_choices(self.league.currentData(), self.season.currentData())
        self._changed()

    @property
    def scope(self) -> Scope:
        group = self.league.currentData() or self._rank.bracket or TOP
        return Scope(group, self.season.currentData())

    def filter_state(self) -> dict[str, str]:
        """Only what differs from an unfiltered page. Typed names are not kept."""
        state = {"group": self.league.currentData(), "season": self.season.currentData(),
                 "side": self.side.currentData(), "measure": self.measure.currentData()}
        usual = {"side": ANY_PICK, "measure": Measure.PICK.value}
        return {key: value for key, value in state.items() if value and value != usual.get(key)}

    def clear_filters(self) -> None:
        self.search.clear()
        self._fill_choices()
        for box in (self.side, self.measure):
            box.blockSignals(True)
            box.setCurrentIndex(0)
            box.blockSignals(False)
        self._remember({})
        self._changed()

    def show_hero(self, hero_id: str | None) -> None:
        """Details of one hero; None goes back to the overview."""
        self._hero_id = hero_id
        self._fill_hero()
        self._place()
        self._show_fold()
        for panel in (self.list, *self.lists.values(), self.changed):
            panel.chart.mark(hero_id)
        self.hero_area.verticalScrollBar().setValue(0)
        if hero_id and self.isVisible():
            reveal(self.hero_area)

    # Choices

    def _use(self, catalog: HeroCatalog) -> None:
        self._catalog = catalog
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)

    def _fill_choices(self, group: str | None = None, season: str | None = None) -> None:
        stored = self._book.groups()

        def named(name: str, group: str) -> str:
            return name if group in stored else f"{name} (no figures yet)"

        bracket = self._rank.bracket
        first = (f"My league: {group_name(bracket)}" if bracket
                 else "My league (not chosen)")
        leagues = list(reversed(LEAGUES))
        self.league.fill([(first, None), (named("Top players", TOP), TOP),
                          *((named(group_name(g), g), g) for g in leagues)], group)
        self._fill_seasons(season)
        choices = [("Not chosen", None), *((group_name(g), g) for g in leagues)]
        self.mine.fill(choices, self._rank.chosen)
        self.target.fill(choices, self._rank.target)
        self.compare.fill([("My league", None), *choices[1:]], self._rank.comparison)
        self.found.setText(group_name(self._rank.found) if self._rank.found else "")
        self.found.parentWidget().setVisible(bool(self._rank.found))

    def _fill_seasons(self, chosen: str | None) -> None:
        seasons = self._book.seasons(self.scope.group)
        self.season.fill([
            (f"Newest: {seasons[0].season}" if seasons else "Newest", None),
            *((origin.season, origin.season_code) for origin in seasons[1:])], chosen)

    def _rank_edited(self) -> None:
        self._rank = replace(self._rank, chosen=self.mine.currentData(),
                             target=self.target.currentData(),
                             comparison=self.compare.currentData())
        self._fill_choices(self.league.currentData(), self.season.currentData())
        self.rank_changed.emit(self._rank)
        self._changed()

    def _filters_changed(self) -> None:
        if self.sender() is self.league:
            self._fill_seasons(None)
        self._remember(self.filter_state())
        self._changed()

    def _changed(self) -> None:
        """Fill the page, or wait until somebody looks at it."""
        self._stale = True
        if self.isVisible():
            self._fill()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._stale:
            self._fill()

    # Filling

    def _fill(self) -> None:
        self._stale = False
        origin = self._book.origin(self.scope)
        side = self.side.currentData()
        self.measure.setEnabled(side == ANY_PICK)
        self._say_scope(origin)
        reason = self._nothing(origin, side)
        self.empty_box.setVisible(reason is not None)
        self.body.setVisible(reason is None)
        if reason is not None:
            self.empty.say(*reason)
            self.update_button.setVisible(origin is None)
        else:
            self._fill_figures(origin)
            self._fill_list()
            self._fill_overview(origin)
            self.overview.arrange(again=True)
            self._fill_hero()
        self._arrange(again=True)

    def _nothing(self, origin: Origin | None, side: str) -> tuple[str, str] | None:
        """Why there is nothing to show, and what to do."""
        whose = group_name(self.scope.group)
        if origin is None:
            if not self._book.groups():
                return ("No statistics on this PC yet",
                        "They come with the next update and then work offline.")
            return (f"No figures for {whose} yet",
                    "They come with the next update. Figures of other players are not shown "
                    "in their place; choose them above if you want to see them.")
        if side == SECOND_PICK:
            return ("Second pick: not collected",
                    "The figures collected here do not tell the side that picks second apart.")
        if side == FIRST_PICK and self._book.ranking(Measure.FIRST, self.scope) is None:
            return (f"First picks of {whose}: not collected",
                    "They are collected for top players only.")
        return None

    def _say_scope(self, origin: Origin | None) -> None:
        state = self.filter_state()
        parts = [f"Figures of: {group_name(self.scope.group)}"]
        if origin:
            looked = self._book.looked(self.scope.group)
            parts += [f"{origin.season}, {_span(origin)}",
                      "number of matches not published" if origin.battles is None
                      else f"{origin.battles:,} matches", origin.source_name,
                      self._book.freshness(self.scope).text]
            if looked:
                parts.append(looked_text(looked))
        if self.side.currentData() != ANY_PICK:
            parts.append(self.side.currentText())
        self.now.setText(" · ".join(parts))
        self.now.setToolTip(ZONE_NOTE if origin and origin.stamp else "")
        self.clear.setVisible(bool(state) or bool(self.search.text()))
        self.fold.setText(f"Filters and league ({len(state)})" if state else "Filters and league")

        said, kind = [], "info"
        if self._rank.bracket is None:
            said.append("Choose your league to compare with players of your level."
                        + (" Until then you see top players, who play differently from most "
                           "leagues." if self.scope.group == TOP else ""))
        if origin:
            fresh = self._book.freshness(self.scope)
            if fresh.past_season or fresh.age is not Age.CURRENT:
                said.append(fresh.text + ". They still show what was played then.")
                kind = "warning"
        if self._book.problems:
            said.append("A damaged statistics file was passed over: "
                        + ", ".join(sorted(self._book.problems)) + ".")
            kind = "warning"
        if said:
            self.notice.say(" ".join(said), kind)
        else:
            self.notice.hide()

    def _name(self, hero_id: str) -> str:
        hero = self._heroes.get(hero_id)
        return hero.name if hero else f"Unknown hero ({hero_id})"

    def _face(self, hero_id: str):
        hero = self._heroes.get(hero_id)
        return (lambda: self._pictures.icon(hero)) if hero else None

    def _fill_figures(self, origin: Origin) -> None:
        def top(measure: Measure) -> tuple[str, str, str] | None:
            found = self._book.ranking(measure, self.scope)
            if not found:
                return None  # nobody publishes it: an empty figure would say nothing
            of = "of matches" if found[0].figure.sample else "as published"
            return (NAMES[measure], self._name(found[0].hero),
                    f"{percent(found[0].figure.value)} {of}")

        picked = self._book.ranking(Measure.PICK, self.scope)
        average = self._book.average(self.scope)
        behind = self._book.heroes_covering(0.9, self.scope) or ()
        self.figures.set_items(list(filter(None, [
            None if origin.battles is None else
            ("Matches", f"{origin.battles:,}", period_text(origin.since, origin.until)),
            ("Heroes picked", str(len(picked)), f"{len(behind)} make up 90% of all picks"),
            top(Measure.PICK), top(Measure.PREBAN),
            ("Average win rate", percent(average.value),
             "of all heroes here, by matches played") if average else None])))

    def _row(self, hero_id: str, figure: Figure, measure: Measure) -> Row:
        name = self._name(hero_id)
        return Row(hero_id, name, figure.value, percent(figure.value),
                   "" if figure.sample is None or measure in (Measure.PICK, Measure.PREBAN,
                                                              Measure.FIRST)
                   else f"of {figure.sample:,}",
                   f"{name}: {SHORT[measure].lower()} {figure_text(figure)}",
                   figure.interval, self._face(hero_id))

    def _hint(self, measure: Measure, origin: Origin) -> str:
        if measure in (Measure.WIN, Measure.BAN):
            middle = f" {self._middle()}" if measure is Measure.WIN else ""
            return f"Only heroes with at least {MIN_GAMES} matches.{middle}"
        return "How popular a hero is, not how strong." if measure is Measure.PICK else ""

    def _middle(self) -> str:
        """What the small line in the middle of win rates stands for."""
        average = self._book.average(self.scope)
        return f"The small line marks {percent(average.value)}, the average here." \
            if average else ""

    def _order(self) -> Measure:
        """What the long list is ordered by."""
        if self.side.currentData() == FIRST_PICK:
            return Measure.FIRST
        return Measure(self.measure.currentData())

    def _fill_list(self) -> None:
        origin = self._book.origin(self.scope)
        if origin is None:
            return
        measure = self._order()
        found = self._book.ranking(measure, self.scope)
        words = self.search.text()
        self.clear.setVisible(bool(self.filter_state()) or bool(words))
        chart = self.list.chart
        chart.title = NAMES[measure]
        self.list.title.setText(NAMES[measure])
        if found is None:
            chart.set_rows([])
            self.list.say("", empty="Not collected for this league." if measure in (
                Measure.PREBAN, Measure.FIRST) else _UNRANKED)
            return
        if words.strip():
            wanted = {hero.id for hero in self._index.search(words)}
            found = [share for share in found if share.hero in wanted]
        chart.set_rows([self._row(share.hero, share.figure, measure) for share in found])
        chart.mark(self._hero_id)
        self.list.say(scope_text(origin), self._hint(measure, origin),
                      "" if found else "No hero with such a name has figures here.")

    def _fill_overview(self, origin: Origin) -> None:
        average = self._book.average(self.scope)
        if average:
            for panel in (self.lists[Measure.WIN], self.partners, self.enemies):
                panel.chart.centre(average.value)
        for measure, panel in self.lists.items():
            found = self._book.ranking(measure, self.scope)
            # The long list beside it shows this order already; what is not published says so
            # in one line of the list instead of an empty frame.
            panel.setVisible(measure != self._order() and found is not None)
            if found:
                panel.chart.set_rows([self._row(share.hero, share.figure, measure)
                                      for share in found[:SHORT_LIST]])
            panel.say(scope_text(origin) if found else "",
                      self._hint(measure, origin) if found else "",
                      "" if found else "Too few matches so far.")
        changes = self._book.changes(Measure.PICK, self.scope)
        if changes is None:
            self.changed.say("", empty="Shown once there are figures of the same players and "
                                       "season from at least a week earlier.")
            return
        rows = []
        for c in changes[:SHORT_LIST]:
            name, points = self._name(c.hero), f"{c.points * 100:+.1f} points"
            sure = {True: "More than chance alone explains.",
                    False: "Chance alone can explain it.",
                    None: "Without the number of matches nobody can tell whether it is chance."}
            rows.append(Row(
                c.hero, name, abs(c.points), points, f"now {percent(c.now.value)}",
                f"{name}: {_short(c.before)} until {day_text(c.before.date)}, "
                f"{_short(c.now)} until {day_text(c.now.date)}. {sure[c.clear]}",
                None, self._face(c.hero)))
        self.changed.chart.set_rows(rows)
        self.changed.say(scope_text(origin),
                         "Both figures count from the start of the season."
                         if rows else "", "" if rows else "Nothing to compare.")

    # One hero

    def _fill_hero(self) -> None:
        hero_id = self._hero_id
        rows = self.list.chart.rows
        if hero_id is None and rows and self._shape in (Shape.WIDE, Shape.VERY_WIDE):
            hero_id = rows[0].key  # there is room for details at once
        if hero_id is None:
            return
        self._shown_hero = hero_id
        self.who_beats.setVisible(hero_id in self._heroes)
        self.list.chart.mark(hero_id)
        self.banner.show_hero(self._heroes.get(hero_id), self._name(hero_id))
        stats = self._book.hero(hero_id, self.scope)
        self.hero_figures.setVisible(stats is not None)
        self.detail.setVisible(stats is not None)
        whose = group_name(self.scope.group)
        if stats is None:
            self.hero_note.setText(f"No figures for this hero among {whose}: not picked, or too "
                                   "rarely to be published.")
            return
        self.hero_note.setText(" ".join(self._remarks(stats)))
        self._fill_hero_figures(stats)
        self._fill_pairs(stats)
        self._fill_worn(stats)
        self._fill_trends(stats)
        self.compare_heroes.show_hero(self._book, hero_id, self.scope, [
            share.hero for share in self._book.ranking(Measure.PICK, self.scope) or ()])
        self.detail.arrange(again=True)

    def _remarks(self, stats: HeroStats) -> list[str]:
        said = [scope_text(stats.origin) + "."]
        if stats.rare:
            said.append("Hardly ever picked here, so its win and ban rates may rest on very few "
                        "matches.")
        average = self._book.average(self.scope)
        if average and stats.origin.battles is None:
            said.append(f"Win rates here average {percent(average.value)}: compare with that, "
                        "not with 50%.")
        hero, origin = self._heroes.get(stats.hero), stats.origin
        inside = [day for day in (hero.changes or () if hero else ())
                  if origin.since < day <= origin.until]
        if inside:
            said.append(f"This hero was changed on {day_text(max(inside))}: the figures mix "
                        "matches from before and after.")
        return said

    def _fill_hero_figures(self, stats: HeroStats) -> None:
        items = []
        for measure in (Measure.PICK, Measure.WIN, Measure.BAN, Measure.PREBAN, Measure.FIRST):
            figure = getattr(stats, measure)
            if figure is not None:
                note = ("matches not published" if figure.sample is None
                        else f"of {figure.sample:,}")
                if measure in (Measure.WIN, Measure.BAN) and figure.interval:
                    low, high = figure.interval
                    note += f", {low * 100:.1f} to {high * 100:.1f}%"
                items.append((SHORT[measure], percent(figure.value), note))
            elif stats.origin.battles is not None:
                items.append((SHORT[measure], "Too few", "not enough matches yet"
                              if stats.played is None or measure is Measure.BAN
                              else f"only {stats.played:,} of {MIN_GAMES} matches"))
        self.hero_figures.set_items(items)

    def _pair_row(self, pair: PairStats, how: str) -> Row:
        name = self._name(pair.other)
        gap = (f"{abs(pair.gap) * 100:.1f} points {'below' if pair.gap < 0 else 'above'} what "
               "both heroes' own win rates let expect")
        return Row(pair.other, name, pair.win.value, percent(pair.win.value),
                   f"{pair.win.sample:,} matches",
                   f"{how} {name}: won {figure_text(pair.win)}. {gap}"
                   + ("." if pair.clear else ", which chance can explain."),
                   pair.win.interval, self._face(pair.other))

    def _fill_pairs(self, stats: HeroStats) -> None:
        origin, counted = stats.origin, stats.origin.battles is not None
        scope = scope_text(origin)
        for panel, pairs, how in (
                (self.enemies, self._book.matchups(stats.hero, self.scope), "Against"),
                (self.partners, self._book.partners(stats.hero, self.scope), "With")):
            panel.setVisible(counted)
            panel.chart.set_rows([self._pair_row(p, how) for p in pairs[:MOST_PAIRS]])
            many = f"The {MOST_PAIRS} met most often. " if len(pairs) > MOST_PAIRS else ""
            panel.say(scope if pairs else "",
                      f"{many}What happened, not why: this alone proves no counter and no "
                      f"synergy. {self._middle()}" if pairs else "",
                      "" if pairs else f"None with at least {MIN_TOGETHER} matches.")
        for panel, heroes in ((self.good_with, stats.good_with),
                              (self.weak_against, stats.weak_against)):
            panel.setVisible(not counted)
            panel.chart.set_rows([
                Row(hero, self._name(hero), None, "", "no figure given",
                    f"{self._name(hero)}: named by {origin.source_name} without any figure",
                    None, self._face(hero)) for hero in heroes])
            panel.say(scope if heroes else "",
                      f"{origin.source_name} names these heroes and gives neither a figure nor a "
                      "reason." if heroes else "", "" if heroes else "None named.")

    def _fill_worn(self, stats: HeroStats) -> None:
        counted = stats.origin.battles is not None
        for panel, worn, what in ((self.sets, stats.sets, "set"),
                                  (self.artifacts, stats.artifacts, "artifact")):
            panel.setVisible(counted)
            rows = [Row(str(n), " + ".join(entry.names), entry.figure.value,
                        percent(entry.figure.value), "",
                        f"{' + '.join(entry.names)}: {figure_text(entry.figure)}",
                        entry.figure.interval) for n, entry in enumerate(worn)]
            panel.chart.set_rows(rows)
            panel.say(f"{scope_text(stats.origin)}. Known for {worn[0].figure.sample:,} matches "
                      "of this hero" if rows else "",
                      f"The most common only, each as a share of matches with a known {what}."
                      if rows else "", "" if rows else "Too few matches with a known choice.")

    def _fill_trends(self, stats: HeroStats) -> None:
        self.preban_trend.setVisible(stats.origin.battles is not None)
        for panel, measure in ((self.pick_trend, Measure.PICK), (self.win_trend, Measure.WIN),
                               (self.preban_trend, Measure.PREBAN),
                               (self.ban_trend, Measure.BAN)):
            trend = self._book.trend(stats.hero, measure, self.scope)
            last = len(trend.points) - 1
            points = []
            for n, point in enumerate(trend.points):
                figure, day = point.figure, day_text(point.day)
                points.append(Point(
                    point.day, figure and figure.value, percent(figure.value) if figure else "",
                    f"Until {day}: {figure_text(figure)}" if figure
                    else f"Until {day}: no figure, too few matches or none",
                    figure and figure.interval, n < last and trend.gap_after(n)))
            known = sum(point.value is not None for point in points)
            panel.chart.set_points(points)
            panel.say(scope_text(stats.origin) if known > 1 else "",
                      "Each point counts from the start of the season to that day."
                      if known > 1 else "",
                      "" if known > 1 else "A line needs figures of at least two days. More come "
                      "with every update.")

    # Shape

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def minimumSizeHint(self) -> QSize:
        """What it needs folded. In a low window it folds, so it never makes one higher,
        not even while another page is in view."""
        hint = super().minimumSizeHint()
        return QSize(hint.width(), min(hint.height(), 460, 26 * self.fontMetrics().lineSpacing()))

    def _arrange(self, again: bool = False) -> None:
        shape = shape_of(self.size())
        # On large and upright displays text and rows take a step up instead of only more.
        large = is_large(self.width(), self.height())
        if large != self._large:
            self._large = large
            for part in self.inside.findChildren(QWidget):  # with a stylesheet none inherits it
                font = part.font()
                if part.property(_POINTS) is None:
                    part.setProperty(_POINTS, font.pointSizeF())
                font.setPointSizeF(part.property(_POINTS) * (1.25 if large else 1))
                part.setFont(font)
        if shape != self._shape or again:
            moved, self._shape = shape != self._shape, shape
            if moved and not self._stale:
                self._fill_hero()
            self.inside.setMaximumWidth(3600 if shape is Shape.VERY_WIDE else 16777215)
            self._place()
        self._show_fold()

    def _show_fold(self) -> None:
        """In small, low and upright windows the filters wait behind one button."""
        folds = self._shape in (Shape.SMALL, Shape.PORTRAIT) or self.height() < LOW
        self.fold.setVisible(folds)
        self.choices.setVisible(not folds or self.fold.isChecked())
        # Where it is tight, the figures at a glance make room for open filters or large text.
        tight = (self.height() < LOW and self.fold.isChecked()
                 or self.height() < 28 * self.fontMetrics().lineSpacing())
        self.figures.keep_to_one_row(self.height() < LOW)
        # The figures of all give way to a hero where there is room for one of the two only.
        asked = self._hero_id is not None and self._shape in (Shape.SMALL, Shape.PORTRAIT)
        self.figures.setVisible(self.empty_box.isHidden() and not tight and not asked)

    def _place(self) -> None:
        """Put list, overview and hero where this shape wants them."""
        parts = (self.list_box, self.overview_area, self.hero_area)
        for part in parts:
            self._grid.removeWidget(part)
        for n in range(3):
            self._grid.setColumnStretch(n, 0)
            self._grid.setRowStretch(n, 0)
        both = self._shape in (Shape.WIDE, Shape.VERY_WIDE)
        hero = self._hero_id is not None or both and bool(self.list.chart.rows)
        self.back.setVisible(not both)
        if self._shape is Shape.PORTRAIT:
            self._grid.addWidget(self.list_box, 0, 0)
            self._grid.addWidget(self.hero_area if hero else self.overview_area, 1, 0)
            self._grid.setRowStretch(0, 2)
            self._grid.setRowStretch(1, 5 if hero else 4)
            self._grid.setColumnStretch(0, 1)
        elif both:
            wide = self._shape is Shape.VERY_WIDE
            for column, (part, share) in enumerate(zip(
                    parts, (5, 9, 10) if wide else (5, 5, 9), strict=True)):
                self._grid.addWidget(part, 0, column)
                self._grid.setColumnStretch(column, share)
            self._grid.setRowStretch(0, 1)
        else:
            self._grid.addWidget(self.list_box, 0, 0)
            self._grid.addWidget(self.hero_area if hero else self.overview_area, 0, 1)
            self._grid.setColumnStretch(0, 5)
            self._grid.setColumnStretch(1, 6 if self._shape is Shape.SMALL else 11)
            self._grid.setRowStretch(0, 1)
        self.overview_area.setVisible(both or not hero)
        self.hero_area.setVisible(hero)
