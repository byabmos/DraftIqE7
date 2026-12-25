"""Hero facts: the data model, validation and loading.

The file format is described in docs/hero_data_format.md. Only hero facts belong
here; statistics, draft rules and strategy are separate layers.
"""

import json
import logging
import os
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TypeVar

SCHEMA_VERSION = 5
READABLE_VERSIONS = (3, 4, SCHEMA_VERSION)  # an update must not lose installed data
# "none" is what the app holds before any data is installed; no file may claim it.
SAMPLE, VERIFIED, NONE = "sample", "verified", "none"
SAMPLE_PREFIX = "sample:"
# Where installed hero data lives inside the user data folder.
INSTALLED_FILE = Path("hero_data") / "heroes.json"
PREVIOUS_FILE = Path("hero_data") / "heroes.previous.json"
# A checked release that waits to be used, and what then becomes the previous one.
NEXT_FILE = Path("hero_data") / "heroes.next.json"
KEPT_FILE = Path("hero_data") / "heroes.kept.json"

# Sources the owner has approved for this private, household app. Terms and limits
# of each are recorded in docs/data_sources.md. Data naming any other is refused.
APPROVED_SOURCES: frozenset[str] = frozenset({
    "smilegate", "fribbels", "e7meta", "epicsevenbuilds", "excoff", "sidekick",
    "ceciliabot", "meowtoko", "steamnews", "e7baron", "gachagg",
    "draftiqe7",
})

MAX_BYTES = 20 * 1024 * 1024
MAX_HEROES = 5000  # a sanity limit, not the size of the game's roster
MAX_TEXT = 4000
MAX_NAME = 200
_ID = re.compile(r"[a-z0-9]{1,30}:[a-z0-9_.-]{1,100}")
_PORTRAIT_FILE = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}\.(png|jpg|webp)")
# Windows opens a device, not a file, for these names whatever the extension.
_DEVICE_NAME = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])\..*")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
AWAKENED, MAXED = SKILL_FORMS = ("awakened", "maxed")
EFFECT_KINDS = ("buff", "debuff", "mechanic")
_SHA256 = re.compile(r"[0-9a-f]{64}")

_Entry = TypeVar("_Entry", "Effect", "Artifact", "ExclusiveEquipment")

log = logging.getLogger("draftiqe7")


class CatalogError(ValueError):
    """The hero data file is missing something or cannot be trusted."""


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    attribution: str
    url: str | None
    permission: str | None  # what allows its use here, and any limit
    version: str | None = None  # the source's own release or data date
    retrieved: date | None = None


@dataclass(frozen=True)
class Skill:
    slot: int
    name: str | None  # None means unknown
    description: str | None  # None means unknown
    passive: bool | None = None  # None means unknown
    enhancements: tuple[str | None, ...] | None = None  # by level; None means unknown
    effects: tuple[str, ...] | None = None  # IDs of buffs, debuffs and mechanics
    # Turns: as the text, with all enhancements, if `form` is known, else before them.
    cooldown: int | None = None  # 0 means none, None unknown
    soulburn: str | None = None
    source: str | None = None  # only if not the source of the hero's other skills
    # Which form the text is: AWAKENED, with all enhancements and improved by the third
    # awakening, or MAXED, with all enhancements. None: unknown, and maybe mixed.
    form: str | None = None
    maxed: str | None = None  # of an awakened form: the text before that awakening
    basic: str | None = None  # the text before all enhancements, where it differs


@dataclass(frozen=True)
class Effect:
    id: str
    name: str
    kind: str  # one of EFFECT_KINDS
    description: str | None
    source: str


@dataclass(frozen=True)
class Artifact:
    id: str
    name: str
    hero_class: str | None  # None means unknown
    any_class: bool
    effect: str | None
    source: str
    rarity: int | None = None


@dataclass(frozen=True)
class ExclusiveEquipment:
    id: str
    name: str
    hero: str  # hero ID
    options: tuple[str, ...] | None  # None means unknown
    source: str


@dataclass(frozen=True)
class Awakening:
    rank: int
    effect: str | None  # None means unknown


@dataclass(frozen=True)
class Portrait:
    file: str
    sha256: str


@dataclass(frozen=True)
class Hero:
    id: str  # stable: never reused or changed, because rosters refer to it
    name: str
    element: str | None  # None means unknown
    hero_class: str | None  # None means unknown
    source: str
    skills: tuple[Skill, ...] | None = None  # None means unknown
    awakenings: tuple[Awakening, ...] | None = None  # None means unknown
    portrait: Portrait | None = None
    version_of: str | None = None  # the original hero, for an alternate version
    stats: tuple[tuple[str, float], ...] | None = None  # None means unknown
    imprints: tuple[str, ...] | None = None  # None means unknown
    rarity: int | None = None  # stars; None means unknown
    zodiac: str | None = None  # None means unknown
    released: date | None = None  # None means unknown
    icon: Portrait | None = None  # small square picture
    changes: tuple[date, ...] | None = None  # known balance changes; None means unknown
    provenance: tuple[tuple[str, str], ...] = ()  # field and the source it came from
    skill_tree: tuple[str, ...] | None = None  # specialty change bonuses; None means unknown
    notes: tuple[str, ...] = ()  # disagreements between sources, and limits


@dataclass(frozen=True)
class HeroCatalog:
    dataset_kind: str
    data_version: str
    updated: date
    elements: tuple[str, ...]
    classes: tuple[str, ...]
    sources: tuple[Source, ...]
    heroes: tuple[Hero, ...]
    # None means the dataset does not cover this at all.
    effects: tuple[Effect, ...] | None = None
    artifacts: tuple[Artifact, ...] | None = None
    exclusive_equipment: tuple[ExclusiveEquipment, ...] | None = None

    @property
    def data_ready(self) -> bool:
        """True only for data from approved sources."""
        return self.dataset_kind == VERIFIED

    def ids(self) -> frozenset[str]:
        return frozenset(hero.id for hero in self.heroes)

    def attribution(self) -> str:
        """The credit lines of every source, for display."""
        return " ".join(source.attribution for source in self.sources)

    def source(self, source_id: str) -> Source:
        return next(source for source in self.sources if source.id == source_id)


    def coverage(self) -> dict[str, tuple[int, int]]:
        """For each kind of hero fact: heroes where it is known, and all heroes."""
        fields = {
            "element": "element", "class": "hero_class", "skills": "skills",
            "awakenings": "awakenings", "imprints": "imprints", "stats": "stats",
            "rarity": "rarity", "zodiac": "zodiac", "release dates": "released",
            "icons": "icon", "portraits": "portrait",
        }
        return {
            label: (sum(getattr(h, field) is not None for h in self.heroes), len(self.heroes))
            for label, field in fields.items()
        }


NO_DATA = HeroCatalog(NONE, "none", date.min, (), (), (), ())


def _object(
    value: object, what: str, required: set[str], optional: set[str] | None = None
) -> dict:
    if not isinstance(value, dict):
        raise CatalogError(f"{what} must be an object")
    missing = required - value.keys()
    unknown = value.keys() - required - (optional or set())
    if missing:
        raise CatalogError(f"{what} is missing: {', '.join(sorted(missing))}")
    if unknown:
        raise CatalogError(f"{what} has unknown fields: {', '.join(sorted(unknown))}")
    return value


def _text(value: object, what: str) -> str:
    """Text for reading. It may have several lines."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise CatalogError(f"{what} is missing or invalid")
    # Control characters and broken Unicode can neither be shown nor saved safely.
    if any(unicodedata.category(char) in ("Cc", "Cs") and char not in "\n\t" for char in value):
        raise CatalogError(f"{what} contains characters that are not text")
    return value


def _maybe_text(value: object, what: str) -> str | None:
    return None if value is None else _text(value, what)


def _name(value: object, what: str) -> str:
    """A short label on one line."""
    text = _text(value, what)
    if len(text) > MAX_NAME or not text.isprintable():
        raise CatalogError(f"{what} must be one short line")
    return text


def _maybe_name(value: object, what: str) -> str | None:
    return None if value is None else _name(value, what)


def _list(value: object, what: str) -> list:
    if not isinstance(value, list):
        raise CatalogError(f"{what} must be a list")
    return value


def _unique(values: list, what: str) -> None:
    seen = set()
    for value in values:
        if value in seen:
            raise CatalogError(f"Duplicate {what}: {value}")
        seen.add(value)


def _number(value: object, what: str) -> int:
    if type(value) is not int or not 1 <= value <= 99:
        raise CatalogError(f"{what} must be a whole number from 1 to 99")
    return value


def _names(value: object, what: str) -> tuple[str, ...]:
    names = [_name(item, what) for item in _list(value, what)]
    _unique(names, what)
    return tuple(names)


def _texts(raw: object, what: str) -> tuple[str, ...] | None:
    """A list of texts, or None when unknown."""
    return None if raw is None else tuple(_text(item, what) for item in _list(raw, what))


def _texts_with_gaps(raw: object, what: str) -> tuple[str | None, ...] | None:
    """Like _texts, but single items may be unknown too."""
    return None if raw is None else tuple(_maybe_text(item, what) for item in _list(raw, what))


def _stats(raw: object, who: str) -> tuple[tuple[str, float], ...] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise CatalogError(f"Stats of {who} must be an object")
    for name, value in raw.items():
        _name(name, f"A stat name of {who}")
        # The range also refuses NaN and infinity.
        if type(value) not in (int, float) or not 0 <= value <= 1_000_000:
            raise CatalogError(f"A stat of {who} is not a plausible number")
    return tuple(raw.items())


def _date(value: object, what: str) -> date:
    try:
        if not _DATE.fullmatch(value):  # type: ignore[arg-type]
            raise ValueError("not in the documented form")
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as error:
        raise CatalogError(f"{what} must be a date such as 2026-01-31") from error


def _maybe_date(value: object, what: str) -> date | None:
    return None if value is None else _date(value, what)


def _maybe_number(value: object, what: str) -> int | None:
    return None if value is None else _number(value, what)


def _identifier(value: object, what: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise CatalogError(f"{what} is not a valid ID: {value!r}")
    return value


def _effect(raw: object) -> Effect:
    entry = _object(raw, "An effect", {"id", "name", "kind", "source"}, {"description"})
    if entry["kind"] not in EFFECT_KINDS:
        raise CatalogError(f"An effect must be one of: {', '.join(EFFECT_KINDS)}")
    return Effect(
        _identifier(entry["id"], "Effect ID"), _name(entry["name"], "Effect name"),
        entry["kind"], _maybe_text(entry.get("description"), "Effect description"),
        _text(entry["source"], "Effect source"),
    )


def _artifact(raw: object) -> Artifact:
    entry = _object(
        raw, "An artifact", {"id", "name", "hero_class", "source"},
        {"any_class", "effect", "rarity"})
    any_class = entry.get("any_class", False)
    if type(any_class) is not bool or (any_class and entry["hero_class"] is not None):
        raise CatalogError("An artifact is for one class or for any class")
    return Artifact(
        _identifier(entry["id"], "Artifact ID"), _name(entry["name"], "Artifact name"),
        _maybe_name(entry["hero_class"], "Artifact class"), any_class,
        _maybe_text(entry.get("effect"), "Artifact effect"),
        _text(entry["source"], "Artifact source"),
        _maybe_number(entry.get("rarity"), "Artifact rarity"),
    )


def _equipment(raw: object) -> ExclusiveEquipment:
    entry = _object(raw, "Exclusive equipment", {"id", "name", "hero", "source"}, {"options"})
    return ExclusiveEquipment(
        _identifier(entry["id"], "Equipment ID"), _name(entry["name"], "Equipment name"),
        _identifier(entry["hero"], "Equipment hero"),
        _texts(entry.get("options"), "Equipment options"),
        _text(entry["source"], "Equipment source"),
    )


def _collection(
    raw: object, what: str, read: Callable[[object], _Entry]
) -> tuple[_Entry, ...] | None:
    if raw is None:
        return None
    items = tuple(read(item) for item in _list(raw, what))
    _unique([item.id for item in items], f"{what} ID")
    return items


def _source(raw: object) -> Source:
    entry = _object(raw, "Source", {"id", "name", "attribution"},
                    {"url", "permission", "version", "retrieved"})
    return Source(
        id=_name(entry["id"], "Source id"),
        name=_name(entry["name"], "Source name"),
        attribution=_text(entry["attribution"], "Source attribution"),
        url=_maybe_name(entry.get("url"), "Source url"),
        permission=_maybe_text(entry.get("permission"), "Source permission"),
        version=_maybe_name(entry.get("version"), "Source version"),
        retrieved=_maybe_date(entry.get("retrieved"), "Source retrieval date"),
    )


def _skills(raw: object, who: str) -> tuple[Skill, ...] | None:
    if raw is None:
        return None
    skills = []
    for item in _list(raw, f"Skills of {who}"):
        entry = _object(
            item, f"A skill of {who}", {"slot", "name"},
            {"description", "passive", "enhancements", "effects", "cooldown", "soulburn",
             "source", "form", "maxed", "basic"},
        )
        passive = entry.get("passive")
        if passive is not None and type(passive) is not bool:
            raise CatalogError(f"'passive' of {who} must be true, false or null")
        skills.append(Skill(
            _number(entry["slot"], f"A skill slot of {who}"),
            _maybe_name(entry["name"], f"A skill name of {who}"),
            _maybe_text(entry.get("description"), f"A skill description of {who}"),
            passive,
            _texts_with_gaps(entry.get("enhancements"), f"Skill enhancements of {who}"),
            _texts(entry.get("effects"), f"Skill effects of {who}"),
            0 if entry.get("cooldown") == 0 and entry["cooldown"] is not False else _maybe_number(
                entry.get("cooldown"), f"A cooldown of {who}"),
            _maybe_text(entry.get("soulburn"), f"A soulburn effect of {who}"),
            _maybe_name(entry.get("source"), f"A skill source of {who}"),
            _form(entry.get("form"), who),
            _maybe_text(entry.get("maxed"), f"A skill description of {who}"),
            _maybe_text(entry.get("basic"), f"A skill description of {who}"),
        ))
    _unique([skill.slot for skill in skills], f"skill slot of {who}")
    return tuple(sorted(skills, key=lambda skill: skill.slot))


def _form(value: object, who: str) -> str | None:
    if value is not None and value not in SKILL_FORMS:
        raise CatalogError(f"A skill of {who} has an unknown form")
    return value


def _awakenings(raw: object, who: str) -> tuple[Awakening, ...] | None:
    if raw is None:
        return None
    awakenings = []
    for item in _list(raw, f"Awakenings of {who}"):
        entry = _object(item, f"An awakening of {who}", {"rank"}, {"effect"})
        awakenings.append(Awakening(
            _number(entry["rank"], f"An awakening rank of {who}"),
            _maybe_text(entry.get("effect"), f"An awakening effect of {who}"),
        ))
    _unique([item.rank for item in awakenings], f"awakening rank of {who}")
    return tuple(sorted(awakenings, key=lambda item: item.rank))


def _portrait(raw: object, who: str) -> Portrait | None:
    if raw is None:
        return None
    entry = _object(raw, f"Portrait of {who}", {"file", "sha256"})
    file, digest = entry["file"], entry["sha256"]
    # A plain lower-case file name: it can never point outside the portrait folder.
    if not isinstance(file, str) or not _PORTRAIT_FILE.fullmatch(file) or (
        _DEVICE_NAME.fullmatch(file)
    ):
        raise CatalogError(f"Portrait file name of {who} is not allowed")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise CatalogError(f"Portrait checksum of {who} is not a SHA-256")
    return Portrait(file, digest)


def _hero(raw: object) -> Hero:
    entry = _object(
        raw, "A hero", {"id", "name", "element", "hero_class", "source"},
        {"skills", "awakenings", "portrait", "version_of", "stats", "imprints", "rarity",
         "zodiac", "released", "icon", "changes", "provenance", "notes", "skill_tree"},
    )
    hero_id = _identifier(entry["id"], "Hero ID")
    changes = entry.get("changes")
    provenance = entry.get("provenance") or {}
    if not isinstance(provenance, dict):
        raise CatalogError(f"Provenance of {hero_id} must be an object")
    return Hero(
        id=hero_id,
        name=_name(entry["name"], f"Name of {hero_id}"),
        element=_maybe_name(entry["element"], f"Element of {hero_id}"),
        hero_class=_maybe_name(entry["hero_class"], f"Class of {hero_id}"),
        source=_text(entry["source"], f"Source of {hero_id}"),
        skills=_skills(entry.get("skills"), hero_id),
        awakenings=_awakenings(entry.get("awakenings"), hero_id),
        portrait=_portrait(entry.get("portrait"), hero_id),
        version_of=_maybe_name(entry.get("version_of"), f"Original of {hero_id}"),
        stats=_stats(entry.get("stats"), hero_id),
        imprints=_texts(entry.get("imprints"), f"Imprints of {hero_id}"),
        rarity=_maybe_number(entry.get("rarity"), f"Rarity of {hero_id}"),
        zodiac=_maybe_name(entry.get("zodiac"), f"Zodiac of {hero_id}"),
        released=_maybe_date(entry.get("released"), f"Release date of {hero_id}"),
        icon=_portrait(entry.get("icon"), hero_id),
        changes=None if changes is None else tuple(
            _date(item, f"A change of {hero_id}")
            for item in _list(changes, f"Changes of {hero_id}")),
        provenance=tuple(
            (_name(field, "A field name"), _name(source, f"Provenance of {hero_id}"))
            for field, source in provenance.items()),
        skill_tree=_texts(entry.get("skill_tree"), f"Skill tree of {hero_id}"),
        notes=_texts(entry.get("notes"), f"Notes of {hero_id}") or (),
    )


def _extras(catalog: HeroCatalog) -> list:
    return [
        *(catalog.effects or ()), *(catalog.artifacts or ()), *(catalog.exclusive_equipment or ())
    ]


def _require_sample_labels(catalog: HeroCatalog) -> None:
    """Invented data must look invented wherever it is shown."""
    labels: list[str | None] = [*catalog.elements, *catalog.classes]
    for entry in [*catalog.heroes, *_extras(catalog)]:
        if not entry.id.startswith(SAMPLE_PREFIX):
            raise CatalogError(f"Sample IDs must start with '{SAMPLE_PREFIX}'")
        labels.append(entry.name)
    for hero in catalog.heroes:
        for skill in hero.skills or ():
            labels += [skill.name, skill.description, skill.soulburn, skill.maxed, skill.basic,
                       *(skill.enhancements or ())]
        labels += [awakening.effect for awakening in hero.awakenings or ()]
        labels += [*(hero.imprints or ()), *(hero.skill_tree or ()), hero.zodiac,
                   *(name for name, _ in hero.stats or ())]
    labels += [effect.description for effect in catalog.effects or ()]
    labels += [artifact.effect for artifact in catalog.artifacts or ()]
    for item in catalog.exclusive_equipment or ():
        labels += item.options or ()
    if any(label is not None and not label.startswith("Sample ") for label in labels):
        raise CatalogError("Every text in a sample dataset must start with 'Sample '")


def _check_references(catalog: HeroCatalog) -> None:
    """Everything that points at something else must point at something listed."""
    sources = {source.id for source in catalog.sources}
    effects = {effect.id for effect in catalog.effects or ()}
    originals = {hero.id: hero.version_of for hero in catalog.heroes}
    for hero in catalog.heroes:
        if hero.element is not None and hero.element not in catalog.elements:
            raise CatalogError(f"{hero.id} has an element that is not listed")
        if hero.hero_class is not None and hero.hero_class not in catalog.classes:
            raise CatalogError(f"{hero.id} has a class that is not listed")
        if hero.version_of is not None and (
            hero.version_of == hero.id or originals.get(hero.version_of, "") is not None
        ):
            raise CatalogError(f"{hero.id} must be a version of a listed original hero")
        named = [source for _, source in hero.provenance]
        named += [skill.source for skill in hero.skills or () if skill.source]
        if not sources.issuperset(named):
            raise CatalogError(f"{hero.id} names a source that is not listed")
        for skill in hero.skills or ():
            if not effects.issuperset(skill.effects or ()):
                raise CatalogError(f"A skill of {hero.id} has an effect that is not listed")
    for entry in [*catalog.heroes, *_extras(catalog)]:
        if entry.source not in sources:
            raise CatalogError(f"{entry.id} names a source that is not listed")
    for artifact in catalog.artifacts or ():
        if artifact.hero_class is not None and artifact.hero_class not in catalog.classes:
            raise CatalogError(f"{artifact.id} has a class that is not listed")
    for item in catalog.exclusive_equipment or ():
        if item.hero not in originals:
            raise CatalogError(f"{item.id} belongs to a hero that is not listed")


def parse_catalog(raw: object, approved: frozenset[str] = APPROVED_SOURCES) -> HeroCatalog:
    """Validate everything or nothing: one bad entry refuses the whole dataset."""
    if not isinstance(raw, dict):
        raise CatalogError("Hero data must be an object")
    version = raw.get("schema_version")
    if type(version) is int and version > SCHEMA_VERSION:
        raise CatalogError("This hero data needs a newer version of the app")
    if type(version) is not int or version not in READABLE_VERSIONS:
        raise CatalogError("Unsupported hero data format")
    data = _object(
        raw, "Hero data",
        {"schema_version", "dataset_kind", "data_version", "updated", "elements",
         "classes", "sources", "heroes"},
        {"notice", "effects", "artifacts", "exclusive_equipment"},
    )
    kind = data["dataset_kind"]
    if kind not in (SAMPLE, VERIFIED):
        raise CatalogError("Unknown kind of hero data")
    updated = _date(data["updated"], "'updated'")
    entries = _list(data["heroes"], "'heroes'")
    if not entries or len(entries) > MAX_HEROES:
        raise CatalogError("The number of heroes is not plausible")

    catalog = HeroCatalog(
        dataset_kind=kind,
        data_version=_name(data["data_version"], "'data_version'"),
        updated=updated,
        elements=_names(data["elements"], "element"),
        classes=_names(data["classes"], "class"),
        sources=tuple(_source(item) for item in _list(data["sources"], "'sources'")),
        heroes=tuple(_hero(item) for item in entries),
        effects=_collection(data.get("effects"), "effect", _effect),
        artifacts=_collection(data.get("artifacts"), "artifact", _artifact),
        exclusive_equipment=_collection(
            data.get("exclusive_equipment"), "exclusive equipment", _equipment),
    )
    source_ids = [source.id for source in catalog.sources]
    _unique(source_ids, "source")
    _unique([hero.id for hero in catalog.heroes], "hero ID")
    _unique([picture.file for hero in catalog.heroes
             for picture in (hero.portrait, hero.icon) if picture], "portrait file")
    _check_references(catalog)

    if kind == SAMPLE:
        _require_sample_labels(catalog)
    else:
        if any(e.id.startswith(SAMPLE_PREFIX) for e in [*catalog.heroes, *_extras(catalog)]):
            raise CatalogError("Verified data cannot contain sample entries")
        for source in catalog.sources:
            if source.id not in approved or not source.url or not source.permission:
                raise CatalogError(f"Source '{source.id}' is not approved for use")
        if not catalog.sources:
            raise CatalogError("Verified data must name its sources")
    return catalog


def _no_repeated_keys(pairs: list) -> dict:
    _unique([key for key, _ in pairs], "field")
    return dict(pairs)


def parse_content(content: bytes, approved: frozenset[str]) -> HeroCatalog:
    if len(content) > MAX_BYTES:
        raise CatalogError("Hero data is too large")
    try:
        raw = json.loads(content.decode("utf-8"), object_pairs_hook=_no_repeated_keys)
    except CatalogError:
        raise
    except (ValueError, RecursionError) as error:
        raise CatalogError("Hero data is not readable JSON") from error
    return parse_catalog(raw, approved)


def _read(path: Path) -> bytes | None:
    """The file's content, or None if there is no such file."""
    try:
        with path.open("rb") as file:
            return file.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise CatalogError(f"Could not read hero data: {path.name}") from error


def load_catalog(path: Path, approved: frozenset[str] = APPROVED_SOURCES) -> HeroCatalog:
    content = _read(path)
    if content is None:
        raise CatalogError(f"Could not read hero data: {path.name}")
    return parse_content(content, approved)


def write_safely(path: Path, content: bytes) -> None:
    """Replace a file completely or not at all, even if the power fails."""
    temporary = path.with_suffix(".tmp")
    try:
        with temporary.open("wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            log.warning("Could not remove %s", temporary.name, exc_info=True)
        raise


def stage_hero_data(
    directory: Path, content: bytes, approved: frozenset[str] = APPROVED_SOURCES
) -> HeroCatalog:
    """Check a new release and lay it ready. The release in use is not touched.

    Everything slow happens here, so that `activate_hero_data` is instant. Raises
    CatalogError if the release is bad or cannot be saved.
    """
    catalog = parse_content(content, approved)
    installed = directory / INSTALLED_FILE
    try:
        current = _read(installed)
        if current is not None:
            parse_content(current, approved)
    except CatalogError:
        current = None  # damaged: it must not replace the last good release
    if current == content:
        current = None  # keeping a copy of itself would lose the earlier release
    try:
        installed.parent.mkdir(parents=True, exist_ok=True)
        if current is None:
            (directory / KEPT_FILE).unlink(missing_ok=True)
        else:
            write_safely(directory / KEPT_FILE, current)
        write_safely(directory / NEXT_FILE, content)
    except OSError as error:
        raise CatalogError(f"Hero data could not be saved: {error.strerror or error}") from error
    return catalog


def activate_hero_data(directory: Path) -> None:
    """Use the staged release, keeping the last good one. Two renames, never half done.

    Touches only the hero data folder, never the user's database.
    """
    try:
        if (directory / KEPT_FILE).exists():
            os.replace(directory / KEPT_FILE, directory / PREVIOUS_FILE)
        os.replace(directory / NEXT_FILE, directory / INSTALLED_FILE)
    except OSError as error:
        raise CatalogError(f"Hero data could not be saved: {error.strerror or error}") from error


def drop_staged(directory: Path) -> None:
    for name in (NEXT_FILE, KEPT_FILE):
        (directory / name).unlink(missing_ok=True)


def install_hero_data(
    directory: Path, content: bytes, approved: frozenset[str] = APPROVED_SOURCES
) -> HeroCatalog:
    """Check a new release, then put it in place, keeping the last good one.

    Raises CatalogError and leaves the release in use alone if the new one is bad
    or cannot be saved.
    """
    catalog = stage_hero_data(directory, content, approved)
    activate_hero_data(directory)
    return catalog


def load_hero_database(
    directory: Path,
    approved: frozenset[str] = APPROVED_SOURCES,
    *,
    allow_sample: bool = False,
) -> tuple[HeroCatalog, str | None]:
    """The installed hero data, else the last good release, else no data at all.

    Returns the catalogue and, when installed data had to be refused, the reason.
    Invented sample data is for tests: the app itself never shows it.
    """
    problem = None
    for name in (INSTALLED_FILE, PREVIOUS_FILE):
        try:
            content = _read(directory / name)
            if content is not None:
                catalog = parse_content(content, approved)
                if catalog.dataset_kind == SAMPLE and not allow_sample:
                    raise CatalogError("This is invented test data, not Epic Seven data")
                return catalog, problem
        except CatalogError as error:
            log.warning("Hero data in %s was refused: %s", name.name, error)
            problem = problem or str(error)
    return NO_DATA, problem
