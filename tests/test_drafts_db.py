"""Storing drafts, and upgrading a database that knew none."""

import sqlite3

import pytest

from draftiqe7.db import database
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.roster import Playstyle, Readiness


@pytest.fixture
def db():
    connection = open_database(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def two(db):
    profiles = ProfileRepository(db)
    return DraftRepository(db), profiles.create("One").id, profiles.create("Two").id


def test_running_draft_is_replaced_then_ended(two):
    drafts, one, _ = two
    assert drafts.running(one) is None
    drafts.keep(one, "a")
    drafts.keep(one, "b", "won", "good")
    running = drafts.running(one)
    assert (running.record, running.result, running.note) == ("b", "won", "good")
    drafts.end(one)
    assert drafts.running(one) is None
    drafts.keep(one, "c")
    drafts.end(one)
    assert [draft.record for draft in drafts.history(one)] == ["c", "b"]


def test_profiles_never_see_each_others_drafts(two, db):
    drafts, one, other = two
    for profile, text in ((one, "a"), (other, "b")):
        drafts.keep(profile, text)
        drafts.end(profile)
        drafts.keep(profile, text + "2")
    stored = drafts.history(one)[0]
    drafts.describe(other, stored.id, "lost", "x")
    drafts.delete(other, stored.id)
    drafts.delete_history(other)
    drafts.discard(other)
    assert drafts.history(one) == [stored] and drafts.running(one).record == "a2"
    assert not drafts.history(other) and drafts.running(other) is None
    ProfileRepository(db).delete(one)
    assert db.execute("SELECT COUNT(*) FROM drafts").fetchone() == (0,)


def test_result_and_note_can_be_changed_later(two):
    drafts, one, _ = two
    drafts.keep(one, "a")
    drafts.end(one)
    drafts.describe(one, drafts.history(one)[0].id, "lost", "too slow")
    assert (drafts.history(one)[0].result, drafts.history(one)[0].note) == ("lost", "too slow")
    with pytest.raises(sqlite3.IntegrityError):
        drafts.describe(one, drafts.history(one)[0].id, "draw", "")


def test_learning_needs_consent_per_profile(two):
    drafts, one, other = two
    assert not drafts.may_learn(one) and not drafts.may_learn(other)
    drafts.set_may_learn(one, True)
    assert drafts.may_learn(one) and not drafts.may_learn(other)
    drafts.set_may_learn(one, False)
    assert not drafts.may_learn(one)


def test_upgrade_keeps_everything_and_makes_a_copy(tmp_path):
    path = tmp_path / "user.db"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:2])
        patch.setattr(database, "SCHEMA_VERSION", 2)
        old = open_database(path)
        profiles = ProfileRepository(old)
        one = profiles.create("One").id
        profiles.set_readiness(one, "h1", Readiness.BUILT)
        profiles.set_unavailable(one, "h1", True)
        profiles.set_speed(one, "h1", 211)
        profiles.set_playstyles(one, {Playstyle.CONTROL})
        profiles.set_include_built(one, True)
        before = profiles.get(one), profiles.roster(one), profiles.playstyles(one)
        old.close()
    new = open_database(path)
    try:
        profiles = ProfileRepository(new)
        assert (profiles.get(one), profiles.roster(one), profiles.playstyles(one)) == before
        assert DraftRepository(new).history(one) == []
    finally:
        new.close()
    assert (tmp_path / "user.db.v2.bak").exists()
