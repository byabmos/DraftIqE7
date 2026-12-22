import pytest

from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.db.repositories import (
    DuplicateProfileError,
    ProfileError,
    ProfileNotFoundError,
    ProfileRepository,
)
from abmos_rta_coach.roster import Playstyle, Readiness, eligible_hero_ids


@pytest.fixture
def repo():
    connection = open_database(":memory:")
    yield ProfileRepository(connection)
    connection.close()


def test_profiles_are_independent(repo):
    first, second = repo.create("First"), repo.create("Second")
    repo.set_readiness(first.id, "sample:1", Readiness.READY)
    repo.set_readiness(second.id, "sample:1", Readiness.PLANNED)
    repo.set_unavailable(first.id, "sample:1", True)
    repo.set_include_built(first.id, True)
    repo.set_playstyles(first.id, [Playstyle.CONTROL])

    other = repo.roster(second.id)["sample:1"]
    assert (other.readiness, other.unavailable) == (Readiness.PLANNED, False)
    assert not repo.get(second.id).include_built
    assert repo.playstyles(second.id) == frozenset()


def test_deleting_a_profile_leaves_others(repo):
    first, second = repo.create("First"), repo.create("Second")
    for profile in (first, second):
        repo.set_readiness(profile.id, "sample:1", Readiness.READY)
    repo.delete(first.id)
    assert [p.name for p in repo.list()] == ["Second"]
    assert "sample:1" in repo.roster(second.id)
    with pytest.raises(ProfileNotFoundError):
        repo.roster(first.id)


def test_new_profile_does_not_inherit_a_deleted_one(repo):
    old = repo.create("Old")
    repo.set_readiness(old.id, "sample:1", Readiness.READY)
    repo.delete(old.id)
    new = repo.create("New")
    assert new.id != old.id
    assert repo.roster(new.id) == {}


def test_names_must_be_unique_and_non_empty(repo):
    repo.create("Player")
    with pytest.raises(DuplicateProfileError):
        repo.create("  PLAYER ")
    with pytest.raises(ProfileError):
        repo.create("   ")
    other = repo.create("Other")
    with pytest.raises(DuplicateProfileError):
        repo.rename(other.id, "player")


def test_changing_readiness_keeps_other_choices(repo):
    profile = repo.create("Player")
    repo.set_readiness(profile.id, "sample:1", Readiness.BUILT)
    repo.set_speed(profile.id, "sample:1", 180)
    repo.set_unavailable(profile.id, "sample:1", True)
    repo.set_readiness(profile.id, "sample:1", Readiness.READY)
    entry = repo.roster(profile.id)["sample:1"]
    assert (entry.speed, entry.unavailable) == (180, True)


def test_cannot_change_a_hero_that_is_not_owned(repo):
    profile = repo.create("Player")
    with pytest.raises(ProfileError):
        repo.set_unavailable(profile.id, "sample:1", True)
    with pytest.raises(ProfileNotFoundError):
        repo.set_readiness(999, "sample:1", Readiness.READY)


def test_marking_available_again_restores_readiness(repo):
    profile = repo.create("Player")
    repo.set_readiness(profile.id, "sample:1", Readiness.READY)
    repo.set_unavailable(profile.id, "sample:1", True)
    assert eligible_hero_ids(repo.roster(profile.id), ["sample:1"]) == frozenset()
    repo.set_unavailable(profile.id, "sample:1", False)
    assert eligible_hero_ids(repo.roster(profile.id), ["sample:1"]) == {"sample:1"}


def test_remove_hero_means_not_owned(repo):
    profile = repo.create("Player")
    repo.set_readiness(profile.id, "sample:1", Readiness.READY)
    repo.remove_hero(profile.id, "sample:1")
    assert repo.roster(profile.id) == {}
