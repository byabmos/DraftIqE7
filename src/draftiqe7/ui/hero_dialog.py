"""Everything the hero database holds about one hero. Read only."""

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QTextBrowser,
    QVBoxLayout,
)

from draftiqe7.models.hero import Hero, HeroCatalog

UNKNOWN = "Unknown"
PORTRAIT_WIDTH, PORTRAIT_HEIGHT = 340, 514


def _html(text: str | None) -> str:
    """Text from the data file, never treated as markup, with its lines kept."""
    return escape(text or UNKNOWN).replace("\n", "<br>")


def _items(values) -> str:
    """None is unknown; an empty list means the data lists none."""
    if values is None:
        return f"<p>{UNKNOWN}</p>"
    if not values:
        return "<p>None listed</p>"
    return "<ul>" + "".join(f"<li>{value}</li>" for value in values) + "</ul>"


def describe(hero: Hero, catalog: HeroCatalog) -> str:
    """The hero as simple HTML. All text from the data file is escaped."""
    names = {entry.id: entry.name for entry in catalog.heroes}
    effects = {effect.id: effect for effect in catalog.effects or ()}
    parts = [
        f"<h2>{escape(hero.name)}</h2>",
        f"<p>{escape(hero.element or 'Unknown element')} &middot; "
        f"{escape(hero.hero_class or 'Unknown class')} &middot; "
        f"{'★' * hero.rarity if hero.rarity else 'Unknown rarity'} &middot; "
        f"{escape(hero.zodiac or 'Unknown sign')}</p>",
        f"<p>Released: {hero.released or UNKNOWN}</p>",
    ]
    came_from = dict(hero.provenance)

    def source_of(field: str) -> str:
        """Who a part comes from, and how old it is if they say."""
        if field not in came_from:
            return ""
        source = catalog.source(came_from[field])
        dated = f", {source.version}" if source.version else ""
        return f" <small>({escape(source.name + dated)})</small>"

    if not catalog.data_ready:
        parts.append("<p><b>Invented sample data, not Epic Seven data.</b></p>")
    if hero.version_of:
        parts.append(f"<p>Alternate version of {escape(names[hero.version_of])}</p>")

    if hero.notes:
        parts.append("<h3>Please note</h3>" + _items([_html(note) for note in hero.notes]))
    parts.append(f"<h3>Skills{source_of('skills')}</h3>")
    if not hero.skills:
        parts.append(_items(hero.skills))
    for skill in hero.skills or ():
        kind = {True: " (passive)", False: "", None: " (active or passive: unknown)"}[skill.passive]
        name = escape(skill.name or "Name unknown")
        turns = f", cooldown {skill.cooldown} turns" if skill.cooldown else ""
        parts.append(f"<p><b>{skill.slot}. {name}</b>{kind}{turns}<br>"
                     f"{_html(skill.description)}</p>")
        if skill.soulburn:
            parts.append(f"<p>Soulburn: {_html(skill.soulburn)}</p>")
        if skill.effects is None:
            parts.append(f"<p>Effects: {UNKNOWN}</p>")
        for effect_id in skill.effects or ():
            effect = effects[effect_id]
            parts.append(f"<p>{effect.kind.capitalize()}: <b>{escape(effect.name)}</b>. "
                         f"{_html(effect.description)}</p>")
        if not skill.enhancements:
            state = UNKNOWN if skill.enhancements is None else "None listed"
            parts.append(f"<p>Enhancements: {state}</p>")
        else:
            parts.append("<p>Enhancements:</p>" + _items(
                [f"+{level}: {_html(text)}"
                 for level, text in enumerate(skill.enhancements, 1)]))

    awakenings = hero.awakenings and [
        f"{item.rank}: {_html(item.effect)}" for item in hero.awakenings]
    stats = hero.stats and [f"{escape(name)}: {value:,}" for name, value in hero.stats]
    imprints = hero.imprints and [_html(text) for text in hero.imprints]
    equipment = None
    if catalog.exclusive_equipment is not None:
        equipment = [
            f"{escape(item.name)}{_items(item.options and [_html(o) for o in item.options])}"
            for item in catalog.exclusive_equipment if item.hero == hero.id
        ]
    changes = hero.changes and [str(day) for day in reversed(hero.changes)]
    for title, field, values in (
        ("Stats at level 60, fully awakened", "stats", stats),
        ("Awakenings", "awakenings", awakenings), ("Imprints", "imprints", imprints),
        ("Exclusive equipment", "", equipment), ("Known balance changes", "changes", changes),
    ):
        parts.append(f"<h3>{title}{source_of(field)}</h3>{_items(values)}")

    parts.append(f"<p>Listed by: {escape(catalog.source(hero.source).attribution)}</p>")
    return "".join(parts)


class HeroDialog(QDialog):
    def __init__(
        self, hero: Hero, catalog: HeroCatalog, portrait: QImage | None = None, parent=None
    ):
        super().__init__(parent)
        self.setWindowTitle(hero.name)
        self.resize(920, 620)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.setHtml(describe(hero, catalog))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        self.portrait = QLabel("No portrait", objectName="muted")
        self.portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.portrait.setFixedWidth(PORTRAIT_WIDTH)
        if portrait is not None:
            ratio = self.devicePixelRatioF()  # sharp on scaled screens
            picture = QPixmap.fromImage(portrait.scaled(
                round(PORTRAIT_WIDTH * ratio), round(PORTRAIT_HEIGHT * ratio),
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            picture.setDevicePixelRatio(ratio)
            self.portrait.setPixmap(picture)
            self.portrait.setAccessibleName(f"Portrait of {hero.name}")
        columns = QHBoxLayout()
        columns.addWidget(self.portrait)
        columns.addWidget(self.text, 1)
        layout.addLayout(columns)
        layout.addWidget(buttons)
