import pytest

from abmos_rta_coach.roster import Readiness, RosterEntry, eligible_hero_ids


def roster(*entries):
    return {entry.hero_id: entry for entry in entries}


EVERY_LEVEL = roster(*(RosterEntry(level.value, level) for level in Readiness))
IDS = [level.value for level in Readiness] + ["unowned"]


def test_only_ready_by_default():
    assert eligible_hero_ids(EVERY_LEVEL, IDS) == {"ready"}


def test_built_only_when_enabled():
    assert eligible_hero_ids(EVERY_LEVEL, IDS, include_built=True) == {"ready", "built"}


@pytest.mark.parametrize("readiness", list(Readiness))
def test_unavailable_is_never_eligible(readiness):
    entries = roster(RosterEntry("a", readiness, unavailable=True))
    assert eligible_hero_ids(entries, ["a"], include_built=True) == frozenset()


def test_heroes_missing_from_catalog_are_not_offered():
    assert eligible_hero_ids(EVERY_LEVEL, ["unowned"]) == frozenset()


def test_excluded_heroes_are_not_offered():
    assert eligible_hero_ids(EVERY_LEVEL, IDS, excluded_ids=["ready"]) == frozenset()
