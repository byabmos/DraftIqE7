import sqlite3
from contextlib import closing

import pytest

from draftiqe7.db import database
from draftiqe7.db.database import SCHEMA_VERSION, DatabaseTooNewError, open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.roster import Playstyle, Readiness


def version(connection):
    return connection.execute("PRAGMA user_version").fetchone()[0]


def test_new_database_gets_current_schema(tmp_path):
    with closing(open_database(tmp_path / "user.db")) as connection:
        assert version(connection) == SCHEMA_VERSION


def test_choices_survive_reopening(tmp_path):
    path = tmp_path / "user.db"
    connection = open_database(path)
    repo = ProfileRepository(connection)
    profile = repo.create("Player")
    repo.set_readiness(profile.id, "sample:1", Readiness.BUILT)
    repo.set_unavailable(profile.id, "sample:1", True)
    repo.set_speed(profile.id, "sample:1", 200)
    repo.set_include_built(profile.id, True)
    repo.set_playstyles(profile.id, [Playstyle.CONTROL, Playstyle.FLEXIBLE])
    connection.close()

    connection = open_database(path)
    repo = ProfileRepository(connection)
    entry = repo.roster(profile.id)["sample:1"]
    assert (entry.readiness, entry.unavailable, entry.speed) == (Readiness.BUILT, True, 200)
    assert repo.get(profile.id).include_built
    assert repo.playstyles(profile.id) == {Playstyle.CONTROL, Playstyle.FLEXIBLE}
    connection.close()


def test_newer_database_is_refused_and_untouched(tmp_path):
    path = tmp_path / "user.db"
    with closing(sqlite3.connect(path)) as raw:
        raw.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    with pytest.raises(DatabaseTooNewError):
        open_database(path)
    with closing(sqlite3.connect(path)) as raw:
        assert version(raw) == SCHEMA_VERSION + 1


def test_failed_schema_setup_leaves_nothing_behind(tmp_path, monkeypatch):
    broken = tmp_path / "broken.sql"
    broken.write_text("CREATE TABLE half_done (id INTEGER); THIS IS NOT SQL;")
    monkeypatch.setattr(database, "MIGRATIONS", (broken,))
    path = tmp_path / "user.db"
    with pytest.raises(sqlite3.Error):
        open_database(path)
    with closing(sqlite3.connect(path)) as raw:
        assert version(raw) == 0
        assert raw.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_database_rejects_unknown_readiness(tmp_path):
    connection = open_database(tmp_path / "user.db")
    profile = ProfileRepository(connection).create("Player")
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO profile_heroes (profile_id, hero_id, readiness) VALUES (?, 'x', 'great')",
            (profile.id,),
        )
    connection.close()


def test_upgrade_from_version_1_keeps_user_data(tmp_path, monkeypatch):
    path = tmp_path / "user.db"
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:1])
        patch.setattr(database, "SCHEMA_VERSION", 1)
        connection = open_database(path)
        repo = ProfileRepository(connection)
        profile = repo.create("Player")
        with connection:  # by hand: today's code also writes what version 1 did not have
            connection.execute(
                "INSERT INTO profile_heroes (profile_id, hero_id, readiness) "
                "VALUES (?, 'sample:1', 'ready')", (profile.id,))
        connection.close()

    connection = open_database(path)
    assert version(connection) == SCHEMA_VERSION
    assert ProfileRepository(connection).roster(profile.id)["sample:1"].readiness is Readiness.READY
    settings = AppSettings(connection)
    settings.set("k", "v")
    assert settings.get("k") == "v"
    connection.close()
