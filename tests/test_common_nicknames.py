"""The list of common nicknames: its checks, and what the search does with it. All invented."""

import copy
import json

import pytest

from draftiqe7.catalog import HeroIndex, without_gear_words
from draftiqe7.knowledge import nicknames
from draftiqe7.knowledge.entries import KnowledgeError
from draftiqe7.models.hero import parse_catalog
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(
    hero(1, name="Sample Frost Zoë", element="Sample Ice", hero_class="Sample Soul Weaver"),
    hero(2, name="Sample Knight of Embers", element="Sample Fire", hero_class="Sample Thief"),
    hero(3, name="Sample Dusk", element="Sample Dark", hero_class="Sample Knight"),
    hero(4, name="Sample Zappy", element="Sample Fire", hero_class="Sample Knight"),
    hero(5, name="Sample Nobody"),
    elements=["Sample Fire", "Sample Ice", "Sample Dark"],
    classes=["Sample Knight", "Sample Thief", "Sample Soul Weaver"]))
GOOD = {"format": 1, "nicknames": [
    {"nickname": "zappy", "heroes": ["sample:3", "sample:1"],
     "sources": [{"name": "Invented page", "url": "https://example.org/names",
                  "seen": "2026-12-25"}]},
    {"nickname": "Old Man", "heroes": ["sample:2"],
     "sources": [{"name": "Invented page", "url": "https://example.org/names",
                  "seen": "2026-12-25"}]}]}


def read(whole):
    return nicknames.parse(json.dumps(whole).encode())


def index():
    return HeroIndex(CATALOG, {name.nickname.casefold(): name.heroes for name in read(GOOD)})


def ids(found):
    return [hero.id[-1] for hero in found]


def test_a_good_file_keeps_source_and_day():
    first, second = read(GOOD)
    assert first.heroes == ("sample:3", "sample:1") and second.nickname == "Old Man"
    assert str(first.sources[0].seen) == "2026-12-25"
    assert first.sources[0].url == "https://example.org/names"


def test_the_file_in_the_app_is_valid():
    names = nicknames.load()
    assert all(name.sources and name.heroes for name in names)


@pytest.mark.parametrize("path, value", [
    (("format",), 2), (("format",), True), (("nicknames",), {}), (("more",), 1),
    (("nicknames", 0, "nickname"), "a"), (("nicknames", 0, "nickname"), "two  spaces"),
    (("nicknames", 0, "nickname"), "x" * 31), (("nicknames", 0, "nickname"), "OLD man"),
    (("nicknames", 0, "nickname"), 5), (("nicknames", 0, "heroes"), []),
    (("nicknames", 0, "heroes"), ["sample:1", "sample:1"]),
    (("nicknames", 0, "heroes"), ["Sample Dusk"]), (("nicknames", 0, "heroes"), "sample:1"),
    (("nicknames", 0, "sources"), []), (("nicknames", 0, "note"), "x"),
    (("nicknames", 0, "sources", 0, "url"), "http://example.org"),
    (("nicknames", 0, "sources", 0, "seen"), "2026-13-01"),
    (("nicknames", 0, "sources", 0, "seen"), "yesterday"),
    (("nicknames", 0, "sources", 0, "name"), " "),
])
def test_a_file_with_one_mistake_is_refused_whole(path, value):
    whole = copy.deepcopy(GOOD)
    place = whole
    for step in path[:-1]:
        place = place[step]
    place[path[-1]] = value
    with pytest.raises(KnowledgeError):
        read(whole)


def test_a_damaged_large_or_missing_file_is_refused_and_the_search_goes_on(
        tmp_path, monkeypatch):
    for content in (b"{", b"\xff\xfe", b"[" * 100_000, b" " * (nicknames.MAX_BYTES + 1)):
        with pytest.raises(KnowledgeError):
            nicknames.parse(content)
    with pytest.raises(KnowledgeError):
        nicknames.load(tmp_path / "none.json")
    monkeypatch.setattr(nicknames, "load", lambda: nicknames.parse(b"{"))
    nicknames.common.cache_clear()
    try:
        assert nicknames.common() == {}
    finally:
        nicknames.common.cache_clear()


def test_a_nickname_of_two_heroes_offers_both_after_the_hero_of_that_name():
    found = index().best_first("zappy")
    assert [(fit, hero.id[-1]) for fit, hero in found] == [(1, "1"), (1, "3"), (2, "4")]
    assert ids(index().search("zappy")) == ids(index().find("zappy")) == ["1", "3", "4"]
    assert ids(hero for _, hero in index().best_first("old m")) == ["2"]


def test_the_players_own_nickname_goes_before_the_common_one():
    own = {"zappy": "sample:2"}
    assert [hero.id[-1] for _, hero in index().best_first("zappy", (), own)] == ["2", "4"]
    assert ids(index().find("zappy", own)) == ["2", "4"]


@pytest.mark.parametrize("typed, wanted", [
    ("fire", "24"), ("fire knight", "24"), ("dark", "3"), ("knight", "234"), ("ml", "3"),
    ("soul weaver", "1"), ("ice zoe", "1"), ("sd", "3"), ("skoe", "2"), ("fi", ""),
    ("fire zappy", "4"), ("", "12345"), ("water", "")])
def test_one_search_understands_names_elements_and_classes(typed, wanted):
    assert ids(index().find(typed)) == list(wanted)


def test_no_gear_is_taken_out_of_the_typed_words():
    assert without_gear_words("Fire  no GEAR knight") == ("fire knight", True)
    assert without_gear_words("without gear") == ("", True)
    assert without_gear_words("no gea") == ("no gea", False)
