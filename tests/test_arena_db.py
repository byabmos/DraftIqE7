"""What the player enters about the Arena, and the upgrade from format 4. Invented heroes."""

import sqlite3
from contextlib import closing
from datetime import date, datetime

import pytest

from draftiqe7.db import database
from draftiqe7.db.arena import ArenaRepository, Week, key_of, monday_of, read_team
from draftiqe7.db.database import SCHEMA_VERSION, open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.roster import Playstyle, Readiness

ARENA = {"arena_battles", "arena_weeks", "arena_guide", "arena_defenses"}
DEFENCE = ("d1", "d2", "d3", "d4")
TEAM, OTHER = ("a1", "a2", "a3", "a4"), ("a1", "a2", "a3", "a9")
DAY = date(2026, 12, 25)  # a Friday


@pytest.fixture
def db():
    connection = open_database(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def two(db):
    profiles = ProfileRepository(db)
    return ArenaRepository(db), profiles.create("One").id, profiles.create("Two").id


def contents(connection):
    names = [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {name: connection.execute(f"SELECT rowid, * FROM {name} ORDER BY rowid").fetchall()
            for name in names}


def fill(arena, profile):
    arena.add(profile, DEFENCE, TEAM, True)
    arena.set_week(profile, DAY, 4, 1)
    arena.enter_guide(profile, DEFENCE, TEAM, 70, 10)
    arena.set_defence(profile, TEAM)


def test_the_same_four_are_the_same_in_any_order(two):
    arena, one, other = two
    for won, defence, team in ((True, DEFENCE, TEAM), (False, DEFENCE[::-1], TEAM[::-1]),
                               (True, DEFENCE, TEAM), (False, DEFENCE, OTHER),
                               (True, ("d1", "d2", "d3", "x"), TEAM)):
        arena.add(one, defence, team, won)
    newest, older = arena.against(one, ("d3", "d1", "d4", "d2"))
    assert (newest.team, newest.won, newest.lost) == (OTHER, 0, 1)
    assert (older.team, older.won, older.lost, older.newest_won) == (TEAM, 2, 1, True)
    assert arena.against(other, DEFENCE) == () == arena.against(one, DEFENCE[:3])
    arena.remove(other, older.newest)  # of another profile: nothing happens
    assert arena.against(one, DEFENCE)[1].won == 2
    arena.remove(one, older.newest)
    assert arena.against(one, DEFENCE)[1].won == 1


def test_only_four_different_heroes_are_a_team(two):
    arena, one, _ = two
    for team in (TEAM[:3], (*TEAM, "a5"), ("a1", "a1", "a2", "a3"), ("a1", "a2", "a3", "")):
        with pytest.raises(ValueError):
            arena.add(one, DEFENCE, team, True)
    assert read_team(key_of(TEAM)) == TEAM
    for text in ("", "{}", "[1, 2, 3, 4]", '["a", "b", "c", null]', "[" * 9999, '["a", "b"]',
                 '["a", "a", "b", "c"]', '[["a"], "b", "c", "d"]'):
        assert read_team(text) is None


def test_a_damaged_battle_is_passed_over(two, db):
    arena, one, _ = two
    arena.add(one, DEFENCE, TEAM, True)
    db.execute("UPDATE arena_battles SET team = 'nonsense'")
    assert arena.against(one, DEFENCE) == ()


def test_the_week_is_asked_once_and_may_be_left(two):
    arena, one, other = two
    assert monday_of(DAY) == "2026-12-21" == monday_of(date(2026, 12, 27))
    assert arena.week(one, DAY) is None
    arena.set_week(one, DAY, None, None)
    assert arena.week(one, DAY) == Week("2026-12-21", None, None) and arena.weeks(one) == ()
    arena.set_week(one, date(2026, 12, 21), 5, 3)  # and may still be said later
    assert arena.weeks(one) == (Week("2026-12-21", 5, 3),)
    assert arena.week(one, date(2026, 12, 28)) is None and arena.week(other, DAY) is None
    with pytest.raises(sqlite3.IntegrityError):
        arena.set_week(one, DAY, 5, None)
    with pytest.raises(sqlite3.IntegrityError):
        arena.set_week(one, DAY, -1, 0)


def test_attacks_are_counted_for_their_week(two):
    arena, one, _ = two
    for day, won in ((20, True), (21, True), (27, False), (28, False)):
        arena.add(one, DEFENCE, TEAM, won, datetime(2026, 12, day, 23, 59))
    assert arena.attacks(one, DAY) == (1, 1)


def test_heroes_met_often_come_first(two):
    arena, one, other = two
    arena.add(one, DEFENCE, TEAM, True)
    arena.add(one, ("d4", "x1", "x2", "x3"), TEAM, True)
    assert arena.seen(one)[0] == "d4" and len(arena.seen(one)) == 7 and arena.seen(other) == ()


def test_the_attack_guide_is_kept_with_its_day(two):
    arena, one, other = two
    arena.enter_guide(one, DEFENCE, TEAM, 71.3, 340, date(2026, 12, 1))
    arena.enter_guide(one, DEFENCE, OTHER, 80.0, 25, DAY)
    arena.enter_guide(one, DEFENCE[::-1], TEAM[::-1], 69.9, 410, DAY)  # looked up again
    first, second = arena.guide(one, DEFENCE)
    assert (first.team, first.win_rate, first.matches) == (OTHER, 80.0, 25)
    assert (second.team, second.win_rate, second.matches, second.entered) == (
        TEAM, 69.9, 410, "2026-12-25")
    assert arena.guide(other, DEFENCE) == ()
    assert arena.against(one, DEFENCE) == ()  # nobody's own battle
    arena.remove_guide(one, first.id)
    assert len(arena.guide(one, DEFENCE)) == 1


def test_the_own_defense_team_keeps_its_places(two):
    arena, one, other = two
    assert arena.defence(one) == (None,) * 4
    arena.set_defence(one, ("a9", None, "a1", "a2"))
    arena.set_defence(other, TEAM)
    assert arena.defence(one) == ("a9", None, "a1", "a2") and arena.defence(other) == TEAM
    with pytest.raises(ValueError):
        arena.set_defence(one, ("a1", "a1", None, None))


def test_a_deleted_profile_takes_its_arena_with_it_and_no_other(two, db):
    arena, one, other = two
    fill(arena, one)
    fill(arena, other)
    ProfileRepository(db).delete(one)
    for table in ARENA:
        assert db.execute(f"SELECT profile_id FROM {table}").fetchall() == [(other,)]


# Upgrading from format 4


def make_format_4(path):
    """A file as 0.11 leaves it: a row in every table, drafts among them."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:4])
        patch.setattr(database, "SCHEMA_VERSION", 4)
        with closing(open_database(path)) as old:
            profiles, drafts = ProfileRepository(old), DraftRepository(old)
            for name in ("Åsa ✦", "Two"):
                one = profiles.create(name).id
                profiles.set_readiness(one, "h1", Readiness.READY)
                profiles.set_speed(one, "h1", 211)
                profiles.set_playstyles(one, {Playstyle.CONTROL})
                for result in ("won", "lost", None):
                    drafts.keep(one, '{"n": 1}', result, "a note", "[]")
                    if result:
                        drafts.end(one)
                AppSettings(old).set(f"rank:{one}", '{"chosen": "champion"}')
                with old:
                    number = old.execute(
                        "INSERT INTO imports (profile_id, format, imported) "
                        "VALUES (?, 'x', '2026-01-01 10:00')", (one,)).lastrowid
                    for sql in (
                        "INSERT INTO imported_heroes (import_id, place, name) VALUES (?, 1, 'S')",
                        "INSERT INTO imported_gear (import_id, place, slot, enhance, worn_by) "
                        "VALUES (?, 1, 'weapon', 15, 1)",
                        "INSERT INTO imported_substats (import_id, gear, place, value, modified) "
                        "VALUES (?, 1, 1, 7, 0)",
                        "INSERT INTO imported_saved_builds VALUES (?, 1, 1, 'tank', 0, '1')",
                        "INSERT INTO import_changes VALUES (?, 'h1', NULL, NULL, NULL, 'ready', "
                        "0, 250)"):
                        old.execute(sql, (number,))
            return contents(old), set(old.execute("SELECT type, name, sql FROM sqlite_master"))


def test_format_4_is_upgraded_without_touching_one_stored_value(tmp_path):
    path = tmp_path / "user.db"
    before, tables = make_format_4(path)
    assert len(before) == 12 and all(before.values())  # sqlite_sequence is one of them
    with closing(open_database(path)) as new:
        after = contents(new)
        assert {name: after[name] for name in before} == before
        assert tables <= set(new.execute("SELECT type, name, sql FROM sqlite_master"))
        assert set(after) - set(before) == ARENA and not any(after[name] for name in ARENA)
        assert new.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
        assert new.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert new.execute("PRAGMA foreign_key_check").fetchall() == []
        assert len(DraftRepository(new).history(1)) == 2
        ArenaRepository(new).add(1, DEFENCE, TEAM, True)
        assert len(DraftRepository(new).history(1)) == 2  # no battle becomes a draft
    with closing(sqlite3.connect(tmp_path / "user.db.v4.bak")) as copy:
        assert contents(copy) == before
        assert copy.execute("PRAGMA user_version").fetchone() == (4,)


def test_a_failed_upgrade_leaves_format_4_as_it_was(tmp_path, monkeypatch):
    path, broken = tmp_path / "user.db", tmp_path / "broken.sql"
    before, _ = make_format_4(path)
    raw = path.read_bytes()
    script = database.MIGRATIONS[4].read_text(encoding="utf-8")
    broken.write_text(script[:script.index("CREATE TABLE arena_guide")] + "NOT SQL;", "utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", (*database.MIGRATIONS[:4], broken))
        with pytest.raises(sqlite3.Error):
            open_database(path)
    assert path.read_bytes() == raw
    with closing(open_database(path)) as again:
        after = contents(again)
        assert {name: after[name] for name in before} == before
