"""Hero model and catalogue loading.

Milestone M1 loads only clearly labelled sample data. The format for verified
data, including provenance, skills, awakenings and portraits, is defined in M5.
"""

import json
from dataclasses import dataclass
from pathlib import Path

SCHEMA_VERSION = 1
SAMPLE_PREFIX = "sample:"
SAMPLE_FILE = Path(__file__).resolve().parent.parent / "data" / "sample_heroes.json"


class CatalogError(ValueError):
    """The hero data file is missing something or cannot be trusted."""


@dataclass(frozen=True)
class Hero:
    id: str
    name: str
    element: str | None  # None means unknown
    hero_class: str | None  # None means unknown


@dataclass(frozen=True)
class HeroCatalog:
    dataset_kind: str
    heroes: tuple[Hero, ...]

    @property
    def data_ready(self) -> bool:
        """False until verified data can be loaded."""
        return self.dataset_kind != "sample"

    def ids(self) -> frozenset[str]:
        return frozenset(hero.id for hero in self.heroes)


def _text(entry: dict, key: str, *, optional: bool = False) -> str | None:
    value = entry.get(key)
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"Hero entry has a missing or invalid '{key}'")
    return value


def parse_catalog(raw: object) -> HeroCatalog:
    if not isinstance(raw, dict) or raw.get("schema_version") != SCHEMA_VERSION:
        raise CatalogError("Unsupported hero data schema version")
    if raw.get("dataset_kind") != "sample":
        raise CatalogError("Only sample datasets can be loaded until verified data is supported")
    entries = raw.get("heroes")
    if not isinstance(entries, list):
        raise CatalogError("'heroes' must be a list")

    heroes: list[Hero] = []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise CatalogError("Each hero must be an object")
        hero = Hero(
            id=_text(entry, "id"),
            name=_text(entry, "name"),
            element=_text(entry, "element", optional=True),
            hero_class=_text(entry, "hero_class", optional=True),
        )
        if not hero.id.startswith(SAMPLE_PREFIX):
            raise CatalogError(f"Sample hero IDs must start with '{SAMPLE_PREFIX}'")
        labels = (hero.name, hero.element, hero.hero_class)
        if any(label is not None and not label.startswith("Sample ") for label in labels):
            raise CatalogError("Sample names, elements and classes must start with 'Sample '")
        if hero.id in seen:
            raise CatalogError(f"Duplicate hero ID: {hero.id}")
        seen.add(hero.id)
        heroes.append(hero)
    return HeroCatalog(dataset_kind="sample", heroes=tuple(heroes))


def load_catalog(path: Path) -> HeroCatalog:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CatalogError(f"Could not read hero data: {path.name}") from error
    return parse_catalog(raw)


def load_sample_catalog() -> HeroCatalog:
    return load_catalog(SAMPLE_FILE)
