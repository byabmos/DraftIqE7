"""Storing an import, undoing it, and upgrading a database from format 3."""

import random
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

import account_files as files
from draftiqe7.account.model import Choices, Speeds
from draftiqe7.account.preview import make_preview
from draftiqe7.account.reading import parse_account
from draftiqe7.db import database
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import SCHEMA_VERSION, open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Playstyle, Readiness, RosterEntry
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(hero(1), hero(2), hero(3)))
ALL = frozenset({"sample:1", "sample:2"})
NEW_TABLES = {"imports", "imported_heroes", "imported_gear", "imported_substats",
              "imported_saved_builds", "import_changes"}
ARENA = {"arena_battles", "arena_weeks", "arena_guide", "arena_defenses"}  # of format 5


@pytest.fixture
def db():
    connection = open_database(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def two(db):
    profiles = ProfileRepository(db)
    return ImportRepository(db), profiles, profiles.create("One").id, profiles.create("Two").id


def preview(profiles, profile, data=None):
    account = parse_account(files.content(data or files.account()))[1]
    return make_preview(account, CATALOG, profiles.roster(profile))


def contents(connection, tables=None):
    names = [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {name: connection.execute(f"SELECT rowid, * FROM {name} ORDER BY rowid").fetchall()
            for name in names if tables is None or name in tables}


# Importing


def test_an_import_is_stored_exactly_as_read(two):
    imports, profiles, one, _ = two
    made = preview(profiles, one)
    imports.apply(one, made, Choices())
    stored = imports.latest(one)
    assert stored.account == made.account and dict(stored.hero_ids) == made.hero_ids()
    assert [len(gear) for gear in stored.worn_by("sample:1")] == [6]
    assert stored.worn_by("sample:3") == ()
    summary = imports.summary(one)
    assert (summary.heroes, summary.recognised, summary.gear, summary.worn,
            summary.saved_builds) == (3, 2, 14, 12, 2)


def test_without_any_tick_only_the_gear_is_stored_and_empty_speeds_filled(two):
    imports, profiles, one, _ = two
    profiles.set_readiness(one, "sample:1", Readiness.PLANNED)
    result = imports.apply(one, preview(profiles, one), Choices())
    assert profiles.roster(one) == {
        "sample:1": RosterEntry("sample:1", Readiness.PLANNED, speed=231)}
    assert result.added == () and result.changed == ("sample:1",)


def test_choices_made_by_hand_survive_an_import_that_adds_everyone(two):
    imports, profiles, one, other = two
    profiles.set_readiness(one, "sample:1", Readiness.READY)
    profiles.set_unavailable(one, "sample:1", True)
    profiles.set_speed(one, "sample:1", 240)
    mine = profiles.roster(one)["sample:1"]
    result = imports.apply(one, preview(profiles, one), Choices(add=ALL, speeds=Speeds.FILL_GAPS))
    assert profiles.roster(one) == {
        "sample:1": mine, "sample:2": RosterEntry("sample:2", Readiness.READY, speed=180)}
    assert result.added == ("sample:2",) and result.changed == ()
    assert profiles.roster(other) == {} and imports.latest(other) is None


def test_a_choice_made_after_the_preview_still_counts(two):
    imports, profiles, one, _ = two
    made = preview(profiles, one)
    profiles.set_readiness(one, "sample:1", Readiness.READY)
    imports.apply(one, made, Choices(add=ALL))
    assert profiles.roster(one)["sample:1"].readiness is Readiness.READY


def test_a_failure_half_way_changes_nothing(two, db):
    imports, profiles, one, _ = two
    imports.apply(one, preview(profiles, one), Choices(add=frozenset({"sample:1"})))
    before = contents(db)
    db.execute("CREATE TRIGGER fail BEFORE INSERT ON import_changes "
               "BEGIN SELECT RAISE(ABORT, 'planned'); END")
    with pytest.raises(sqlite3.Error, match="planned"):
        imports.apply(one, preview(profiles, one), Choices(add=ALL))
    db.execute("DROP TRIGGER fail")
    assert contents(db) == before


def test_only_the_last_two_imports_are_kept(two, db):
    imports, profiles, one, other = two
    imports.apply(other, preview(profiles, other), Choices())
    for _ in range(4):
        imports.apply(one, preview(profiles, one), Choices())
    assert db.execute("SELECT profile_id, COUNT(*) FROM imports GROUP BY 1").fetchall() == [
        (one, 2), (other, 1)]
    assert db.execute("SELECT COUNT(DISTINCT import_id) FROM imported_gear").fetchone() == (3,)


def test_deleting_a_profile_deletes_its_imports_and_no_others(two, db):
    imports, profiles, one, other = two
    for profile in (one, other):
        imports.apply(profile, preview(profiles, profile), Choices(add=ALL))
    kept = imports.latest(other)
    profiles.delete(one)
    assert imports.latest(other) == kept and imports.latest(one) is None
    assert db.execute("SELECT COUNT(*) FROM imported_heroes").fetchone() == (3,)
    profiles.delete(other)
    assert not any(contents(db, NEW_TABLES).values())


# Undoing


def test_one_step_undoes_an_import_completely(two, db):
    imports, profiles, one, other = two
    profiles.set_readiness(one, "sample:1", Readiness.READY)
    profiles.set_speed(one, "sample:1", 240)
    imports.apply(other, preview(profiles, other), Choices(add=ALL))
    before = contents(db)
    imports.apply(one, preview(profiles, one), Choices(
        Readiness.BUILT, ALL, frozenset({"sample:1"}), Speeds.REPLACE))
    assert profiles.roster(one)["sample:1"] == RosterEntry(
        "sample:1", Readiness.BUILT, speed=231)
    assert imports.undo_plan(one).changed_since == ()
    assert set(imports.undo(one)) == ALL
    now = contents(db)
    now.pop("sqlite_sequence"), before.pop("sqlite_sequence")  # the counter of used-up IDs
    assert now == before


def test_undoing_brings_the_import_before_it_back(two):
    imports, profiles, one, _ = two
    imports.apply(one, preview(profiles, one), Choices(add=frozenset({"sample:1"})))
    first = imports.latest(one)
    data = files.account()
    data["items"] = data["items"][:-1]
    imports.apply(one, preview(profiles, one, data), Choices(add=ALL))
    imports.undo(one)
    assert imports.latest(one) == first and set(profiles.roster(one)) == {"sample:1"}
    imports.undo(one)
    assert imports.latest(one) is None and profiles.roster(one) == {}
    assert imports.undo(one) == () and imports.undo_plan(one) is None


@pytest.mark.parametrize("keep", [True, False])
def test_edits_after_the_import_are_named_and_kept_unless_given_up(two, keep):
    imports, profiles, one, _ = two
    imports.apply(one, preview(profiles, one), Choices(add=ALL))
    profiles.set_readiness(one, "sample:1", Readiness.BUILT)
    profiles.set_readiness(one, "sample:3", Readiness.READY)  # nothing to do with the import
    plan = imports.undo_plan(one)
    assert set(plan.heroes) == ALL and plan.changed_since == ("sample:1",)
    imports.undo(one, keep_later_changes=keep)
    assert set(profiles.roster(one)) == ({"sample:1", "sample:3"} if keep else {"sample:3"})


# Upgrading from format 3


def make_format_3(path):
    """A file as an M8 version leaves it: two profiles with everything a player can store."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:3])
        patch.setattr(database, "SCHEMA_VERSION", 3)
        with closing(open_database(path)) as old:
            profiles = ProfileRepository(old)
            chance = random.Random(3)
            for name in ("Åsa ✦", "Two"):
                one = profiles.create(name).id
                for number in range(60):
                    profiles.set_readiness(one, f"h{number}", chance.choice(list(Readiness)))
                    profiles.set_unavailable(one, f"h{number}", chance.random() < 0.2)
                    profiles.set_speed(one, f"h{number}", chance.choice([None, 1, 211, 999]))
                profiles.set_playstyles(one, {Playstyle.CONTROL, Playstyle.STANDARD})
                for number in range(6):  # by hand: today's code writes the new format
                    old.execute(
                        "INSERT INTO drafts (profile_id, started, ended, record, result, note) "
                        "VALUES (?, '2026-12-23 20:15', ?, ?, ?, ?)",
                        (one, number < 5, f'{{"n": {number}}}',
                         chance.choice([None, "won", "lost"]), "a note; with 'signs' –"))
                old.commit()
            profiles.set_include_built(one, True)
            DraftRepository(old).set_may_learn(one, True)
            AppSettings(old).set("last_profile_id", str(one))
            return contents(old), schema(old)


def without_feedback(after):
    """What was there before: the drafts have one new column, which starts empty."""
    assert all(row[-1] == "" for row in after["drafts"])
    return {**after, "drafts": [row[:-1] for row in after["drafts"]]}


def schema(connection):
    return set(connection.execute("SELECT type, name, sql FROM sqlite_master"))


def test_format_3_is_upgraded_without_touching_one_stored_value(tmp_path):
    path = tmp_path / "user.db"
    before, tables = make_format_3(path)
    with closing(open_database(path)) as new:
        after = without_feedback(contents(new))
        assert {name: after[name] for name in before} == before
        assert {entry for entry in tables if entry[1] != "drafts"} <= schema(new)
        assert set(after) - set(before) == NEW_TABLES | ARENA
        assert not any(after[name] for name in NEW_TABLES | ARENA)
        assert new.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
        assert new.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert new.execute("PRAGMA foreign_key_check").fetchall() == []
    with closing(sqlite3.connect(tmp_path / "user.db.v3.bak")) as copy:
        assert contents(copy) == before and schema(copy) == tables
        assert copy.execute("PRAGMA user_version").fetchone() == (3,)


def test_an_upgrade_that_fails_half_way_leaves_format_3_as_it_was(tmp_path, monkeypatch):
    path = tmp_path / "user.db"
    before, tables = make_format_3(path)
    raw = path.read_bytes()
    script = database.MIGRATIONS[3].read_text(encoding="utf-8")
    broken = tmp_path / "broken.sql"
    broken.write_text(script[:script.index("CREATE TABLE imported_substats")]
                      + "UPDATE profiles SET name = 'lost'; THIS IS NOT SQL;", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", (*database.MIGRATIONS[:3], broken))
        with pytest.raises(sqlite3.Error):
            open_database(path)
    assert path.read_bytes() == raw
    with closing(open_database(path)) as again:  # and the next start completes it
        after = without_feedback(contents(again))
        assert {name: after[name] for name in before} == before


def test_a_program_that_dies_during_the_upgrade_loses_nothing(tmp_path):
    path = tmp_path / "user.db"
    before, _ = make_format_3(path)
    script = f"""
import os, sys
sys.path.insert(0, {str(Path(database.__file__).parents[2])!r})
from draftiqe7.db import database
whole = database._statements
def dies(script):
    for number, statement in enumerate(whole(script)):
        if number == 4:
            os._exit(9)
        yield statement
database._statements = dies
database.open_database({str(path)!r})
"""
    assert subprocess.run([sys.executable, "-c", script], timeout=60).returncode == 9
    with closing(open_database(path)) as again:
        after = without_feedback(contents(again))
        assert {name: after[name] for name in before} == before
        assert again.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)


@pytest.mark.parametrize("kind", ["garbage", "folder", "good copy"])
def test_a_backup_that_is_already_there_is_kept_and_stops_nothing(tmp_path, kind):
    path, first = tmp_path / "user.db", tmp_path / "user.db.v3.bak"
    before, _ = make_format_3(path)
    if kind == "folder":
        first.mkdir()
    elif kind == "garbage":
        first.write_bytes(b"not a database")
    else:
        with closing(sqlite3.connect(first)) as other:
            other.execute("CREATE TABLE precious (id INTEGER)")
    old = None if kind == "folder" else first.read_bytes()
    open_database(path).close()
    assert first.is_dir() if old is None else first.read_bytes() == old
    with closing(sqlite3.connect(tmp_path / "user.db.v3.2.bak")) as copy:
        assert contents(copy) == before
    assert not list(tmp_path.glob("*.part"))


def test_repeated_failures_leave_one_backup(tmp_path, monkeypatch):
    path, broken = tmp_path / "user.db", tmp_path / "broken.sql"
    make_format_3(path)
    broken.write_text("THIS IS NOT SQL;")
    monkeypatch.setattr(database, "MIGRATIONS", (*database.MIGRATIONS[:3], broken))
    for _ in range(3):
        with pytest.raises(sqlite3.Error):
            open_database(path)
    assert [found.name for found in tmp_path.glob("user.db.*")] == ["user.db.v3.bak"]


@pytest.mark.parametrize("step", ["mkstemp", "rename"])
def test_without_a_backup_nothing_is_upgraded(tmp_path, monkeypatch, step):
    path = tmp_path / "user.db"
    before, _ = make_format_3(path)

    def refused(*_args):
        raise PermissionError("planned")

    monkeypatch.setattr(database.tempfile if step == "mkstemp" else database.os, step, refused)
    with pytest.raises(database.BackupError, match="Nothing was changed"):
        open_database(path)
    monkeypatch.undo()
    with closing(sqlite3.connect(path)) as old:
        assert old.execute("PRAGMA user_version").fetchone() == (3,)
        assert contents(old) == before
    assert not list(tmp_path.glob("user.db.*"))
    open_database(path).close()  # and once a copy can be made, it goes on
    assert (tmp_path / "user.db.v3.bak").exists()
