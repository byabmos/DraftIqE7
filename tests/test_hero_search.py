import time

from draftiqe7.catalog import HeroIndex
from draftiqe7.models.hero import parse_catalog
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(
    hero(1, name="Sample Zoë Frost", element="Sample Red", hero_class="Sample Guard"),
    hero(2, name="Sample Frost Zed", element="Sample Blue", hero_class="Sample Guard"),
    hero(3, name="Sample Ember", element="Sample Red", hero_class="Sample Caster"),
    hero(4, name="Sample Nobody"),
))


def found(*args, **filters):
    return [h.id[-1] for h in HeroIndex(CATALOG).search(*args, **filters)]


def test_everything_in_order_without_filters():
    assert found() == ["1", "2", "3", "4"]


def test_names_ignore_case_accents_and_word_order():
    assert found("ZOE") == ["1"]
    assert found("frost  sample") == ["1", "2"]
    assert found("frost zoë") == ["1"]
    assert found("nothing") == []


def test_element_class_and_name_combine():
    assert found(element="Sample Red") == ["1", "3"]
    assert found(element="Sample Red", hero_class="Sample Guard") == ["1"]
    assert found("ember", element="Sample Blue") == []


def test_unknown_values_can_be_listed():
    assert found(element=None) == ["4"]
    assert found(hero_class=None) == ["4"]


def test_search_stays_quick_for_a_large_roster():
    many = parse_catalog(dataset(*(hero(n) for n in range(1, 2001))))
    index = HeroIndex(many)
    start = time.perf_counter()
    for _ in range(20):
        assert len(index.search("hero 1999")) == 1
    assert (time.perf_counter() - start) / 20 < 0.05
