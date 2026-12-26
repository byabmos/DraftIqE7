"""The hero details beside the roster: one layout, filled the same way for every hero."""

from html import escape
from itertools import groupby

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBitmap,
    QColor,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.models.hero import AWAKENED, Hero, HeroCatalog, Skill
from draftiqe7.ui.art import Artwork, cutout, element_colour, fade
from draftiqe7.ui.controls import Button, NavBar, rounded
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import NORMAL, Layers, mix, reveal
from draftiqe7.ui.theme import COLOURS, OWN_DENSITY, pick, title_font

UNKNOWN = "Unknown"
WIDTH = 400
BANNER_HEIGHT, ART_WIDTH = 156, 210  # the same for every hero
LOWEST_BANNER = 132  # in the Compact density
# The words beside the hero's face: as wide as that allows, wider where the panel is.
HEADING, WIDE_HEADING = 230, 420
WIDE_FROM = 600  # a panel this wide has room for the wider heading


def _html(text: str | None) -> str:
    """Text from the data file, never treated as markup, with its lines kept."""
    return escape(text or UNKNOWN).replace("\n", "<br>")


def _items(values) -> str:
    """None is unknown; an empty list means the data lists none."""
    if values is None:
        return f"<p>{UNKNOWN}</p>"
    if not values:
        return "<p>None listed</p>"
    return "".join(f"<p style='margin:2px 0'>{value}</p>" for value in values)


def _muted(text: str) -> str:
    return f"<span style='color:{COLOURS['muted']}'>{text}</span>"


def _title(text: str) -> str:
    return f"<h4 style='color:{COLOURS['accent']}; margin:14px 0 4px 0'>{text}</h4>"


def enhancements(steps: tuple[str | None, ...]) -> str:
    """Equal steps in a row are joined: "+1 to +3: +5% damage dealt"."""
    parts, level = [], 1
    for text, run in groupby(steps):
        last = level + len(list(run)) - 1
        levels = f"+{level}" if last == level else f"+{level} to +{last}"
        parts.append(f"{levels}: {_html(text)}")
        level = last + 1
    return "<br>".join(parts)


class Description:
    """Everything known about one hero as simple HTML, one part per tab."""

    def __init__(self, hero: Hero, catalog: HeroCatalog) -> None:
        self._hero = hero
        self._catalog = catalog
        self._effects = {effect.id: effect for effect in catalog.effects or ()}
        self._names = {entry.id: entry.name for entry in catalog.heroes}

    def facts(self) -> str:
        hero = self._hero
        lines = [
            f"{escape(hero.element or 'Unknown element')} &middot; "
            f"{escape(hero.hero_class or 'Unknown class')}",
            f"{'★' * hero.rarity if hero.rarity else 'Unknown rarity'} &middot; "
            f"{escape(hero.zodiac or 'Unknown sign')}",
            f"Released: {hero.released or UNKNOWN}",
        ]
        if hero.version_of:
            lines.append(f"Version of {escape(self._names[hero.version_of])}")
        if not self._catalog.data_ready:
            lines.append("<b>Invented sample data, not Epic Seven data</b>")
        elif hero.notes:
            many = len(hero.notes)
            lines.append(_muted(f"{many} note{'s' if many > 1 else ''} about this data: "
                                "see About"))
        return "<br>".join(lines)

    def skills(self) -> str:
        if not self._hero.skills:
            return _items(self._hero.skills)
        parts = [self._skill(skill) for skill in self._hero.skills]
        if self._hero.skill_tree:
            parts.append(_title("Skill tree bonuses")
                         + _items([_html(text) for text in self._hero.skill_tree]))
        used = dict.fromkeys(e for skill in self._hero.skills for e in skill.effects or ())
        if used:
            parts.append(_title("Effects explained") + _items([
                f"<b>{escape(self._effects[e].name)}</b> "
                f"{_muted(self._effects[e].kind)}: {_html(self._effects[e].description)}"
                for e in used]))
        return "".join(parts)

    def _skill(self, skill: Skill) -> str:
        if skill.passive:
            turns = "Passive"
        elif skill.cooldown is None:
            turns = "Cooldown unknown"
        else:
            turns = f"Cooldown {skill.cooldown} turns" if skill.cooldown else "No cooldown"
        if skill.passive is None:
            turns += ", active or passive unknown"
        rows = [
            _title(f"{skill.slot}. {escape(skill.name or 'Name unknown')}"),
            f"<p style='margin:0'>{_muted(turns)}</p>",
            f"<p style='margin:4px 0'>{_html(skill.description)}</p>",
        ]
        if skill.form == AWAKENED:
            rows.insert(1, f"<p style='margin:0; color:{COLOURS['accent']}'>The third awakening "
                           "improves this skill</p>")
        if skill.soulburn:
            rows.append(f"<p style='margin:4px 0'><b>Soulburn:</b> {_html(skill.soulburn)}</p>")
        if skill.effects is None:
            effects = UNKNOWN
        else:
            effects = ", ".join(escape(self._effects[e].name) for e in skill.effects)
        rows.append(f"<p style='margin:4px 0'><b>Effects:</b> {effects or 'None listed'}</p>")
        for caption, text in (("Before the third awakening", skill.maxed),
                              ("Before enhancements", skill.basic)):
            if text:
                rows.append(f"<p style='margin:4px 0'>{_muted(f'{caption}: {_html(text)}')}</p>")
        if skill.enhancements is None:
            steps = UNKNOWN
        else:
            steps = enhancements(skill.enhancements) or "None listed"
        rows.append(f"<p style='margin:4px 0'><b>Enhancements:</b><br>{steps}</p>")
        return "".join(rows)

    def build(self) -> str:
        hero, catalog = self._hero, self._catalog
        if hero.stats is None:
            stats = _items(None)
        else:
            stats = "<table width='100%'>" + "".join(
                f"<tr><td>{escape(name)}</td><td align='right'><b>{value:,}</b></td></tr>"
                for name, value in hero.stats) + "</table>"
        equipment = None
        if catalog.exclusive_equipment is not None:
            equipment = [
                f"<b>{escape(item.name)}</b>"
                f"{_items(item.options and [_html(option) for option in item.options])}"
                for item in catalog.exclusive_equipment if item.hero == hero.id
            ]
        awakenings = hero.awakenings and [
            f"{item.rank}: {_html(self._improved(item.effect))}" for item in hero.awakenings]
        imprints = hero.imprints and [_html(text) for text in hero.imprints]
        return "".join((
            _title("Stats at level 60, fully awakened"), stats,
            _title("Exclusive equipment"), _items(equipment),
            _title("Imprints"), _items(imprints), _title("Awakenings"), _items(awakenings),
        ))

    def _improved(self, effect: str | None) -> str | None:
        """Which skill the third awakening improves, where that is known."""
        slot = next((skill.slot for skill in self._hero.skills or ()
                     if skill.form == AWAKENED), None)
        return effect.replace("Improves a skill", f"Improves skill {slot}") if (
            effect and slot) else effect

    def about(self) -> str:
        hero, catalog = self._hero, self._catalog
        fields: dict[str, list[str]] = {}
        for field, source in hero.provenance:
            fields.setdefault(source, []).append(field.replace("_", " "))
        for skill in hero.skills or ():
            if skill.source:
                fields.setdefault(skill.source, []).append(f"text of skill {skill.slot}")
        sources = []
        for source_id in fields or {hero.source: ["all"]}:
            source = catalog.source(source_id)
            dated = f", {source.version}" if source.version else ""
            sources.append(f"<b>{escape(source.name + dated)}</b>: "
                           f"{escape(', '.join(fields.get(source_id, ['all'])))}")
        related = [entry.name for entry in catalog.heroes if entry.id != hero.id and (
            entry.version_of == hero.id or entry.id == hero.version_of
            or (hero.version_of and entry.version_of == hero.version_of))]
        return "".join((
            _title("Notes about this data"), _items([_html(note) for note in hero.notes]),
            _title("Known balance changes"),
            _items(hero.changes and [str(day) for day in reversed(hero.changes)]),
            _title("Other versions"), _items([escape(name) for name in related]),
            _title("Where it comes from"), _items(sources),
            f"<p>{_muted(escape(catalog.source(hero.source).attribution))}</p>",
        ))


def trimmed(image: QImage) -> QImage:
    """The picture without its empty, transparent edges. Only for showing it."""
    if not image.hasAlphaChannel() or image.width() < 8 or image.height() < 8:
        return image
    step = max(1, image.width() // 128)  # a small copy is precise enough, and quick
    small = image.scaled(image.width() // step, image.height() // step)
    used = QRegion(QBitmap.fromImage(small.createAlphaMask())).boundingRect()
    if used.isEmpty():
        return image
    return image.copy(QRect(used.x() * step, used.y() * step, (used.width() + 1) * step,
                            (used.height() + 1) * step).intersected(image.rect()))


class _Picture(QLabel):
    """A portrait that always fits the space it has."""

    def __init__(self) -> None:
        super().__init__("No portrait", objectName="muted")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(1, 1)
        self._image: QImage | None = None

    def sizeHint(self) -> QSize:
        """It fits whatever room it has and asks for none: else the picture it showed last
        would push the list above the details out of view."""
        return QSize(1, 1)

    def set_image(self, image: QImage | None) -> None:
        self._image = image and trimmed(image)
        self._draw()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._draw()

    def _draw(self) -> None:
        if self._image is None:
            self.setText("No portrait")
            return
        ratio = self.devicePixelRatioF()  # sharp on scaled screens
        picture = QPixmap.fromImage(self._image.scaled(
            self.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        picture.setDevicePixelRatio(ratio)
        self.setPixmap(picture)


class _Banner(QWidget):
    """The heading: the hero's artwork dissolving into the panel behind the words."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(BANNER_HEIGHT)
        self.setProperty(OWN_DENSITY, True)  # its words stay clear of the hero's face
        self._artwork: Artwork | None = None
        self._element: str | None = None
        self._layers = Layers(self, ms=NORMAL + 60)
        self._ratio = 0.0

    def set_hero(self, hero: Hero, portrait: QImage | None) -> None:
        self._artwork = portrait and Artwork(portrait, hero.id)
        self._element = hero.element
        self._draw(moving=self.isVisible())

    def _draw(self, moving: bool) -> None:
        self._ratio = self.devicePixelRatioF()
        picture = QPixmap(self.size() * self._ratio)
        picture.setDevicePixelRatio(self._ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        painter.setClipPath(rounded(box, 8))
        glow = QLinearGradient(box.topLeft(), box.topRight())
        glow.setColorAt(0.2, QColor(COLOURS["raised"]))
        glow.setColorAt(1, mix(QColor(COLOURS["raised"]), element_colour(self._element), 0.28))
        painter.fillRect(box, glow)
        if self._artwork is not None:
            size = QSize(ART_WIDTH, self.height())
            painter.drawPixmap(QPointF(box.right() - ART_WIDTH, 0), fade(
                cutout(self._artwork, size, 0.42, self._ratio), towards_right=False))
        painter.end()
        self._layers.show(picture, moving)
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._layers.empty:
            self._draw(moving=False)

    def paintEvent(self, _event) -> None:
        if not self._layers.empty and self._ratio != self.devicePixelRatioF():
            self._draw(moving=False)  # moved to a screen with other scaling
        painter = QPainter(self)
        self._layers.paint(painter)


class HeroPanel(QFrame):
    """Stays in the window. Choosing another hero changes its content, never its shape.

    The screen it is on decides its width, and on very wide windows gives the Build page a
    column of its own beside the others.
    """

    closed = Signal()

    def __init__(self, catalog: HeroCatalog, parent=None) -> None:
        super().__init__(parent, objectName="heroPanel")
        self._catalog = catalog
        self.hero_id: str | None = None
        self.setFixedWidth(WIDTH)

        self.name = QLabel(objectName="heroName")
        self.name.setWordWrap(True)
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.facts = QLabel()
        self.facts.setWordWrap(True)
        self.facts.setTextFormat(Qt.TextFormat.RichText)
        self.close_button = Button(icon("close"), "", objectName="tool")
        self.close_button.setToolTip("Close (Esc)")
        self.close_button.setAccessibleName("Close hero details")
        self.close_button.clicked.connect(self.closed)

        self.heading = heading = QWidget()
        words = QVBoxLayout(heading)
        words.setContentsMargins(0, 0, 0, 0)
        words.addWidget(self.name)
        words.addWidget(self.facts)
        words.addStretch()
        self.banner = _Banner()
        top = QHBoxLayout(self.banner)
        top.setContentsMargins(12, 8, 8, 6)
        top.setSpacing(12)
        top.addWidget(heading)
        top.addStretch()
        top.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)

        self.tabs = QTabWidget(objectName="heroTabs")
        self.tabs.setTabBar(NavBar())
        self.pages: dict[str, QTextBrowser] = {}
        for title in ("Skills", "Build", "About"):
            page = QTextBrowser(objectName="heroText")
            page.setOpenLinks(False)
            page.setAccessibleName(f"Hero {title.lower()}")
            self.pages[title] = page
            self.tabs.addTab(page, title)
        self.portrait = _Picture()
        self.tabs.insertTab(2, self.portrait, "Portrait")
        self.tabs.currentChanged.connect(
            lambda _: reveal(self.tabs.currentWidget(), slide=4))

        # The second column, for very wide windows.
        self.second = QWidget()
        side = QVBoxLayout(self.second)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(6)
        side.addWidget(QLabel("BUILD", objectName="caption"))
        self.second.hide()
        columns = QHBoxLayout()
        columns.setSpacing(12)
        columns.addWidget(self.tabs, 1)
        columns.addWidget(self.second, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)
        layout.addWidget(self.banner)
        layout.addLayout(columns, 1)
        self._two = False
        self.fit_density()

    def set_footer(self, widget: QWidget) -> None:
        """What the screen beside it lets the player do with this hero, under the details."""
        self.layout().addWidget(widget)

    def set_width(self, width: int | None) -> None:
        """A width of its own beside the list, or None: whatever its place gives it."""
        if width is None:
            self.setMinimumWidth(min(WIDTH, pick(360, 340)))
            self.setMaximumWidth(16_777_215)
        else:
            self.setFixedWidth(width)

    def set_columns(self, two: bool) -> None:
        if two == self._two:
            return
        self._two = two
        build = self.pages["Build"]
        if two:
            self.tabs.removeTab(self.tabs.indexOf(build))
            self.second.layout().addWidget(build)
            build.show()
        else:
            self.second.layout().removeWidget(build)
            self.tabs.insertTab(1, build, "Build")
        self.second.setVisible(two)
        self.fit_density()

    def fit_density(self) -> None:
        """Sizes that follow the density and the size of the text, the same for every hero."""
        small = pick(28, 26)
        self.close_button.setFixedSize(small, small)
        wide = self.width() >= WIDE_FROM
        self.heading.setFixedWidth(WIDE_HEADING if wide else HEADING)
        # lines for the name and the facts, more where the heading is narrow and they wrap
        words = ((1 if wide else 2) * QFontMetricsF(title_font(16)).lineSpacing()
                 + (5 if wide else 7) * QFontMetricsF(self.facts.font()).lineSpacing() + 18)
        self.banner.setFixedHeight(max(pick(BANNER_HEIGHT, LOWEST_BANNER), round(words)))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if (event.size().width() >= WIDE_FROM) != (self.heading.width() == WIDE_HEADING):
            self.fit_density()

    def show_hero(self, hero: Hero, portrait: QImage | None) -> None:
        """Fill the panel. The tab in use stays, so heroes can be compared."""
        self.hero_id = hero.id
        text = Description(hero, self._catalog)
        self.name.setText(hero.name)
        self.facts.setText(text.facts())
        for title, content in (
            ("Skills", text.skills()), ("Build", text.build()), ("About", text.about())
        ):
            self.pages[title].setHtml(content)
        self.portrait.set_image(portrait)
        self.banner.set_hero(hero, portrait)
        for picture in (self.banner, self.portrait):
            picture.setAccessibleName(
                f"Portrait of {hero.name}" if portrait else f"No portrait of {hero.name}")

    def text(self) -> str:
        """All the text in the panel, as the user can read it."""
        return "\n".join([self.name.text(), self.facts.text(),
                          *(page.toPlainText() for page in self.pages.values())])
