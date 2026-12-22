import json

import pytest

from abmos_rta_coach.models.hero import CatalogError, load_catalog, load_sample_catalog, parse_catalog

HERO = {"id": "sample:1", "name": "Sample Hero A", "element": None, "hero_class": None}


def dataset(*heroes, **overrides):
    return {"schema_version": 1, "dataset_kind": "sample", "heroes": list(heroes), **overrides}


def test_packaged_data_is_labelled_sample_and_not_ready():
    catalog = load_sample_catalog()
    assert catalog.dataset_kind == "sample"
    assert not catalog.data_ready
    assert catalog.heroes
    assert all(h.id.startswith("sample:") and h.name.startswith("Sample") for h in catalog.heroes)


@pytest.mark.parametrize(
    "raw",
    [
        [],
        dataset(HERO, schema_version=2),
        dataset(HERO, dataset_kind="verified"),
        dataset(HERO, heroes="none"),
        dataset("not a hero"),
        dataset(HERO, HERO),
        dataset({**HERO, "id": "c0001"}),
        dataset({**HERO, "name": " "}),
        dataset({**HERO, "element": 3}),
    ],
)
def test_bad_data_is_refused(raw):
    with pytest.raises(CatalogError):
        parse_catalog(raw)


def test_unreadable_file_is_refused(tmp_path):
    path = tmp_path / "heroes.json"
    path.write_text("{not json")
    with pytest.raises(CatalogError):
        load_catalog(path)
    with pytest.raises(CatalogError):
        load_catalog(tmp_path / "missing.json")
    path.write_text(json.dumps(dataset(HERO)))
    assert load_catalog(path).ids() == {"sample:1"}
