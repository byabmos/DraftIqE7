import json
from pathlib import Path

import pytest

from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.knowledge.entries import ENTRIES_FILE, load_entries
from draftiqe7.knowledge.nicknames import FILE as NICKNAMES_FILE
from draftiqe7.knowledge.openings import FILE as OPENINGS_FILE
from draftiqe7.models import hero as hero_data
from draftiqe7.models.hero import (
    APPROVED_SOURCES,
    NO_DATA,
    PREVIOUS_FILE,
    CatalogError,
    install_hero_data,
    load_catalog,
    load_hero_database,
    parse_catalog,
)
from draftiqe7.roster import Readiness
from hero_datasets import (
    artifact,
    dataset,
    effect,
    equipment,
    hero,
    install,
    load_sample_catalog,
    verified,
)

SKILL = {"slot": 1, "name": "Sample Skill", "description": "Sample text."}
AWAKENING = {"rank": 1, "effect": "Sample effect."}
PORTRAIT = {"file": "one.png", "sha256": "0" * 64}


def test_sample_data_is_labelled_and_not_ready():
    catalog = load_sample_catalog()
    assert catalog.dataset_kind == "sample"
    assert not catalog.data_ready
    assert catalog.heroes
    assert all(h.id.startswith("sample:") and h.name.startswith("Sample") for h in catalog.heroes)
    assert all(h.portrait is None for h in catalog.heroes)  # no artwork is bundled
    assert "not Epic Seven data" in catalog.attribution()


def test_skills_awakenings_and_portrait_are_read():
    entry = hero(skills=[SKILL], awakenings=[AWAKENING], portrait=PORTRAIT)
    loaded = parse_catalog(dataset(entry)).heroes[0]
    assert loaded.skills[0].name == "Sample Skill"
    assert loaded.awakenings[0].effect == "Sample effect."
    assert loaded.portrait.file == "one.png"


def test_unknown_is_not_the_same_as_none():
    unknown, empty = parse_catalog(dataset(hero(1), hero(2, skills=[]))).heroes
    assert unknown.skills is None
    assert empty.skills == ()


@pytest.mark.parametrize(
    "raw",
    [
        [],
        dataset(schema_version=2),
        dataset(schema_version="4"),
        dataset(dataset_kind="guess"),
        dataset(updated="yesterday"),
        dataset(updated=None),
        dataset(data_version=""),
        dataset(extra=True),
        dataset(heroes="none"),
        dataset(heroes=[]),
        dataset("not a hero"),
        dataset(hero(1), hero(1)),
        dataset(elements=["Sample Red", "Sample Red"]),
        dataset(sources=[]),
        dataset(hero(id="c0001")),
        dataset(hero(id="Sample:1")),
        dataset(hero(name=" ")),
        dataset(hero(name="Sample " + "x" * 5000)),
        dataset(hero(element=3)),
        dataset(hero(element="Sample Green")),
        dataset(hero(hero_class="Sample Cook")),
        dataset(hero(source="elsewhere")),
        dataset(hero(speed=100)),
        dataset({k: v for k, v in hero().items() if k != "element"}),
        dataset(hero(skills="none")),
        dataset(hero(skills=[SKILL, SKILL])),
        dataset(hero(skills=[{**SKILL, "slot": True}])),
        dataset(hero(skills=[{**SKILL, "name": "Real Skill"}])),
        dataset(hero(awakenings=[{**AWAKENING, "rank": 0}])),
        dataset(hero(awakenings=[{**AWAKENING, "effect": "Attack up"}])),
        dataset(hero(portrait={**PORTRAIT, "file": "../user.db"})),
        dataset(hero(portrait={**PORTRAIT, "file": "C:\\a.png"})),
        dataset(hero(portrait={**PORTRAIT, "file": "one.exe"})),
        dataset(hero(portrait={**PORTRAIT, "sha256": "abc"})),
        dataset(hero(1, portrait=PORTRAIT), hero(2, portrait=PORTRAIT)),
        dataset(hero(portrait={**PORTRAIT, "file": "con.png"})),
        dataset(hero(portrait={**PORTRAIT, "file": "lpt1.webp"})),
        dataset(updated="20260131"),
        dataset(updated="2026-W05-6"),
        dataset(data_version="1\nPrevious session: fine"),
        dataset(data_version="\ud800"),
        dataset(hero(name="Sample \x00")),
        dataset(hero(name="Sample\nHero")),
        dataset(hero(name="Sample " + "x" * 200)),
        dataset(hero(id="sample:" + "x" * 101)),
        dataset(hero(skills=[{**SKILL, "description": "Sample \x07"}])),
        dataset(hero(version_of="sample:9")),
        dataset(hero(version_of="sample:1")),
        dataset(hero(1), hero(2, version_of="sample:1"), hero(3, version_of="sample:2")),
        dataset(hero(stats={"Sample Attack": "high"})),
        dataset(hero(stats={"Sample Attack": float("nan")})),
        dataset(hero(stats={"Attack": 100})),
        dataset(hero(imprints=[""])),
        dataset(hero(skills=[{**SKILL, "passive": "yes"}])),
        dataset(hero(skills=[{**SKILL, "enhancements": ["Damage up"]}])),
        dataset(hero(skills=[{**SKILL, "effects": ["sample:nowhere"]}])),
        dataset(hero(rarity=0)),
        dataset(hero(released="2026-02-30")),
        dataset(hero(changes=["soon"])),
        dataset(hero(zodiac="Aries")),
        dataset(hero(provenance={"skills": "elsewhere"})),
        dataset(hero(provenance=["skills"])),
        dataset(hero(skills=[{**SKILL, "cooldown": -1}])),
        dataset(hero(skills=[{**SKILL, "cooldown": False}])),
        dataset(hero(skills=[{**SKILL, "source": "elsewhere"}])),
        dataset(hero(skill_tree=["More damage"])),
        dataset(hero(skills=[{**SKILL, "soulburn": "More damage"}])),
        dataset(hero(portrait=PORTRAIT, icon=PORTRAIT)),
        dataset(dataset_kind="none"),
        dataset(effects=[effect(kind="spell")]),
        dataset(effects=[effect(), effect()]),
        dataset(artifacts=[artifact(hero_class="Sample Cook")]),
        dataset(artifacts=[artifact(hero_class="Sample Guard", any_class=True)]),
        dataset(artifacts=[artifact(name="Real Artifact")]),
        dataset(exclusive_equipment=[equipment(hero="sample:9")]),
        dataset(exclusive_equipment=[equipment(source="elsewhere")]),
    ],
)
def test_bad_data_is_refused(raw):
    with pytest.raises(CatalogError):
        parse_catalog(raw)


def test_data_from_a_newer_app_says_so():
    with pytest.raises(CatalogError, match="newer version"):
        parse_catalog(dataset(schema_version=5))


def test_data_from_a_source_that_is_not_approved_is_refused():
    assert "test-source" not in APPROVED_SOURCES
    with pytest.raises(CatalogError, match="not approved"):
        parse_catalog(verified())


def test_an_approved_source_with_its_permission_recorded_is_accepted():
    catalog = parse_catalog(verified(), approved=frozenset({"test-source"}))
    assert catalog.data_ready


@pytest.mark.parametrize("missing", ["url", "permission"])
def test_an_approved_source_still_needs_its_record(missing):
    with pytest.raises(CatalogError):
        parse_catalog(verified(**{missing: None}), approved=frozenset({"test-source"}))


@pytest.mark.parametrize(
    "content",
    [b"{not json", b"\xff\xfe", b"[" * 100_000, b'{"schema_version": 3, "schema_version": 3}'],
)
def test_unreadable_or_ambiguous_files_are_refused(tmp_path, content):
    path = tmp_path / "heroes.json"
    path.write_bytes(content)
    with pytest.raises(CatalogError):
        load_catalog(path)


def test_missing_and_oversized_files_are_refused(tmp_path, monkeypatch):
    with pytest.raises(CatalogError):
        load_catalog(tmp_path / "missing.json")
    path = tmp_path / "heroes.json"
    path.write_text(json.dumps(dataset()))
    assert load_catalog(path).ids() == {"sample:1"}
    monkeypatch.setattr(hero_data, "MAX_BYTES", 10)
    with pytest.raises(CatalogError, match="too large"):
        load_catalog(path)


def test_without_installed_data_there_are_no_heroes(tmp_path):
    catalog, problem = load_hero_database(tmp_path)
    assert catalog is NO_DATA
    assert not catalog.heroes and not catalog.data_ready
    assert problem is None


def test_the_app_neither_contains_nor_shows_sample_heroes(tmp_path):
    package = Path(hero_data.__file__).parent.parent
    # The draft rules and the knowledge texts are our own work. Beside them only the owner's
    # public keys, the numbers of revoked keys and the list of common nicknames are shipped.
    rules, access = package / "draft" / "draft_rules.json", package / "access"
    assert set(package.rglob("*.json")) == {
        rules, ENTRIES_FILE, NICKNAMES_FILE, OPENINGS_FILE, access / "public_keys.json",
        access / "revoked_keys.json"}
    # Hero facts have no place in the first two: rules name no heroes, and knowledge names them by
    # ID only, in a format that refuses any other field.
    raw = json.loads(ENTRIES_FILE.read_text(encoding="utf-8"))
    assert raw.keys() == {"schema_version", "entries"}
    assert len(load_entries()) == len(raw["entries"])
    listed = json.loads(rules.read_text(encoding="utf-8"))["rulesets"]
    assert all(not entry["rules"]["season_banned_heroes"]["value"] for entry in listed)
    install(tmp_path, dataset())
    catalog, problem = load_hero_database(tmp_path)
    assert catalog is NO_DATA
    assert "invented" in problem


def test_installed_data_is_used(tmp_path):
    install(tmp_path, dataset(hero(1), hero(99)))
    catalog, problem = load_hero_database(tmp_path, allow_sample=True)
    assert catalog.ids() == {"sample:1", "sample:99"}
    assert problem is None


@pytest.mark.parametrize("bad", [dataset(hero(1), hero(1)), verified()])
def test_refused_installed_data_falls_back_and_says_why(tmp_path, bad):
    path = install(tmp_path, bad)
    before = path.read_bytes()
    catalog, problem = load_hero_database(tmp_path, allow_sample=True)
    assert catalog is NO_DATA
    assert problem
    assert path.read_bytes() == before  # left for inspection


def test_every_kind_of_hero_fact_is_read():
    skill = {**SKILL, "passive": True, "enhancements": ["Sample +1", None],
             "effects": ["sample:e1"]}
    catalog = parse_catalog(dataset(
        hero(1, skills=[skill], stats={"Sample Attack": 100}, imprints=["Sample imprint"]),
        hero(2, version_of="sample:1"),
        effects=[effect()], artifacts=[artifact()], exclusive_equipment=[equipment()],
    ))
    first, second = catalog.heroes
    assert first.skills[0].passive is True
    assert first.skills[0].enhancements == ("Sample +1", None)
    assert first.stats == (("Sample Attack", 100),)
    assert second.version_of == "sample:1"
    assert catalog.effects[0].kind == "buff"
    assert catalog.artifacts[0].any_class
    assert catalog.exclusive_equipment[0].hero == "sample:1"
    assert catalog.coverage()["skills"] == (1, 2)


def test_descriptions_keep_their_lines_and_skills_are_put_in_order():
    skills = [{**SKILL, "slot": 2}, {**SKILL, "slot": 1, "description": "Sample one.\nTwo."}]
    loaded = parse_catalog(dataset(hero(skills=skills))).heroes[0].skills
    assert [skill.slot for skill in loaded] == [1, 2]
    assert loaded[0].description == "Sample one.\nTwo."


def test_data_installed_by_the_last_version_still_opens():
    """Format 3 was in use before; an update of the app must not lose it."""
    assert parse_catalog(dataset(hero(1), schema_version=3)).ids() == {"sample:1"}


def test_a_new_element_needs_no_change_to_the_app():
    data = dataset(hero(element="Sample New"), elements=["Sample Red", "Sample New"])
    assert parse_catalog(data).heroes[0].element == "Sample New"


# Installing a release


def encoded(data):
    return json.dumps(data).encode()


def test_a_good_release_is_used_and_the_last_one_kept(tmp_path):
    install_hero_data(tmp_path, encoded(dataset(data_version="one")))
    install_hero_data(tmp_path, encoded(dataset(data_version="two")))
    assert load_hero_database(tmp_path, allow_sample=True)[0].data_version == "two"
    assert load_catalog(tmp_path / PREVIOUS_FILE).data_version == "one"


def test_installing_the_same_release_again_keeps_the_earlier_one(tmp_path):
    for version in ("one", "two", "two"):
        install_hero_data(tmp_path, encoded(dataset(data_version=version)))
    assert load_catalog(tmp_path / PREVIOUS_FILE).data_version == "one"


def test_a_full_disk_leaves_no_partial_files(tmp_path, monkeypatch):
    install_hero_data(tmp_path, encoded(dataset(data_version="one")))

    def full(descriptor):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(hero_data.os, "fsync", full)
    with pytest.raises(CatalogError, match="No space"):
        install_hero_data(tmp_path, encoded(dataset(data_version="two")))
    assert [p.name for p in (tmp_path / "hero_data").iterdir()] == ["heroes.json"]


def test_an_unreadable_release_does_not_stop_the_app(tmp_path):
    (tmp_path / "hero_data" / "heroes.json").mkdir(parents=True)  # cannot be opened as a file
    catalog, problem = load_hero_database(tmp_path, allow_sample=True)
    assert catalog is NO_DATA
    assert problem


@pytest.mark.parametrize(
    "bad", [b"", b"{", encoded(dataset(hero(1), hero(1))), encoded(verified())])
def test_a_bad_release_changes_nothing(tmp_path, bad):
    install_hero_data(tmp_path, encoded(dataset(data_version="one")))
    before = {p.name: p.read_bytes() for p in (tmp_path / "hero_data").iterdir()}
    with pytest.raises(CatalogError):
        install_hero_data(tmp_path, bad)
    assert {p.name: p.read_bytes() for p in (tmp_path / "hero_data").iterdir()} == before


def test_a_failed_save_keeps_the_release_in_use(tmp_path, monkeypatch):
    install_hero_data(tmp_path, encoded(dataset(data_version="one")))

    def full(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(hero_data.os, "replace", full)
    with pytest.raises(CatalogError, match="No space"):
        install_hero_data(tmp_path, encoded(dataset(data_version="two")))
    monkeypatch.undo()
    assert load_hero_database(tmp_path, allow_sample=True)[0].data_version == "one"


def test_a_damaged_release_falls_back_to_the_last_good_one(tmp_path):
    install_hero_data(tmp_path, encoded(dataset(data_version="one")))
    install_hero_data(tmp_path, encoded(dataset(data_version="two")))
    (tmp_path / "hero_data" / "heroes.json").write_bytes(b"{")
    catalog, problem = load_hero_database(tmp_path, allow_sample=True)
    assert catalog.data_version == "one"
    assert problem
    # The damaged file must not replace the good copy at the next update.
    install_hero_data(tmp_path, encoded(dataset(data_version="three")))
    assert load_catalog(tmp_path / PREVIOUS_FILE).data_version == "one"


def test_installing_never_touches_the_users_database(tmp_path):
    connection = open_database(tmp_path / "user.db")
    repo = ProfileRepository(connection)
    repo.set_readiness(repo.create("Me").id, "sample:1", Readiness.READY)
    connection.close()
    before = (tmp_path / "user.db").read_bytes()
    install_hero_data(tmp_path, encoded(dataset()))
    with pytest.raises(CatalogError):
        install_hero_data(tmp_path, b"{")
    load_hero_database(tmp_path)
    assert (tmp_path / "user.db").read_bytes() == before
