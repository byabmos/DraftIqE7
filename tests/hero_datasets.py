"""Small hero datasets built in code, so tests never need real game data."""

import hashlib
import json
from pathlib import Path

from draftiqe7.models.hero import load_catalog

SAMPLE_FILE = Path(__file__).parent / "data" / "sample_heroes.json"


def load_sample_catalog():
    """Invented heroes. The app itself never contains or accepts them."""
    return load_catalog(SAMPLE_FILE)


def hero(number=1, **changes):
    return {"id": f"sample:{number}", "name": f"Sample Hero {number}", "element": None,
            "hero_class": None, "source": "sample", **changes}


def effect(**changes):
    return {"id": "sample:e1", "name": "Sample Shield", "kind": "buff", "source": "sample",
            **changes}


def artifact(**changes):
    any_class = "hero_class" not in changes
    return {"id": "sample:a1", "name": "Sample Ring", "hero_class": None,
            "any_class": any_class, "source": "sample", **changes}


def equipment(**changes):
    return {"id": "sample:q1", "name": "Sample Charm", "hero": "sample:1", "source": "sample",
            **changes}


def dataset(*heroes, **changes):
    return {
        "schema_version": 3, "dataset_kind": "sample", "data_version": "test-1",
        "updated": "2026-01-31", "elements": ["Sample Red", "Sample Blue"],
        "classes": ["Sample Guard", "Sample Caster"],
        "sources": [{"id": "sample", "name": "Test data", "attribution": "Made for tests."}],
        "heroes": list(heroes) or [hero()], **changes,
    }


def verified(**source_changes):
    """The shape of real data, filled with made-up values."""
    source = {"id": "test-source", "name": "Test source", "attribution": "Credit: test.",
              "url": "https://example.invalid", "permission": "test record", **source_changes}
    entry = {"id": "test:1", "name": "Made Up", "element": None, "hero_class": None,
             "source": source["id"]}
    return dataset(entry, dataset_kind="verified", sources=[source])


def install(directory, data):
    path = directory / "hero_data" / "heroes.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def add_image(directory, name, content):
    """Put an image in the portrait cache and return its entry for a dataset."""
    folder = directory / "hero_data" / "portraits"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content)
    return {"file": name, "sha256": hashlib.sha256(content).hexdigest()}
