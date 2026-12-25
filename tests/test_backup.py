"""Backup and restore of the player's own data: complete, strict, and all or nothing.

Invented heroes only. Every test works in temporary folders.
"""

import hashlib
import json
import os
import sqlite3
import zipfile
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime

import pytest

from draftiqe7.account.fribbels import FRIBBELS
from draftiqe7.backup import (
    BackupFileError,
    Mode,
    create_backup,
    finish_interrupted_restore,
    present_contents,
    read_backup,
    restore,
    safety_folder,
)
from draftiqe7.backup import checking, files, restoring
from draftiqe7.db.arena import ArenaRepository
from draftiqe7.db.database import MIGRATIONS, SCHEMA_VERSION, _statements, open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.knowledge.reviews import REVIEWS_FILE, Decision, Reviews, Verdict
from draftiqe7.roster import Playstyle, Readiness


def decision(entry="counter-a", verdict=Verdict.APPROVED):
    return Decision(entry, "a" * 64, verdict, date(2026, 1, 2))


class Install:
    """One PC: a data folder with a database and reviews."""

    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.db = open_database(directory / "user.db")
        self.profiles = ProfileRepository(self.db)
        self.drafts = DraftRepository(self.db)
        self.settings = AppSettings(self.db)

    def fill(self, name="Alex"):
        """A profile with something of every kind."""
        profile = self.profiles.create(name)
        number = profile.id
        self.profiles.set_readiness(number, "sample:1", Readiness.READY)
        self.profiles.set_readiness(number, "sample:2", Readiness.BUILT)
        self.profiles.set_speed(number, "sample:1", 250)
        self.profiles.set_unavailable(number, "sample:2", True)
        self.profiles.set_include_built(number, True)
        self.profiles.set_playstyles(number, [Playstyle.CONTROL, Playstyle.FLEXIBLE])
        self.drafts.set_may_learn(number, True)
        self.drafts.keep(number, '{"league": "champion"}', "won", f"{name}'s first", "[]")
        self.drafts.end(number)
        self.drafts.keep(number, '{"league": null}', None, f"{name} still drafting")
        self.settings.set(f"rank:{number}", '{"chosen": "champion"}')
        self.settings.set(f"library_filters_{number}", '{"owned": true}')
        self.settings.set(f"stats_filters:{number}", '{"season": "s"}')
        self.settings.set(f"advice_statistics:{number}", "top")
        self.settings.set("last_profile_id", str(number))
        self.settings.set("updates_automatic", "0")
        self._gear(number)
        self._arena(number)
        return number

    def _arena(self, number):
        arena, day = ArenaRepository(self.db), date(2026, 1, 2)
        defence, team = ("sample:1", "sample:2", "sample:3", "sample:4"), (
            "sample:1", "sample:5", "sample:6", "sample:7")
        arena.add(number, defence, team, True, datetime(2026, 1, 2, 3, 4))
        arena.set_week(number, day, 5, 2)
        arena.enter_guide(number, defence, team, 71.3, 340, day)
        arena.set_defence(number, ("sample:1", None, "sample:2", "sample:3"))

    def _gear(self, number):
        with self.db:
            identity = self.db.execute(
                "INSERT INTO imports (profile_id, format, imported) VALUES (?, ?, ?)",
                (number, FRIBBELS.id, "2026-01-01 10:00")).lastrowid
            self.db.execute(
                "INSERT INTO imported_heroes (import_id, place, name, hero_id) "
                "VALUES (?, 1, 'Sample Hero 1', 'sample:1')", (identity,))
            self.db.execute(
                "INSERT INTO imported_gear (import_id, place, slot, enhance, worn_by) "
                "VALUES (?, 1, 'weapon', 15, 1)", (identity,))
            self.db.execute(
                "INSERT INTO imported_substats (import_id, gear, place, value, modified) "
                "VALUES (?, 1, 1, 7, 0)", (identity,))
            self.db.execute(
                "INSERT INTO imported_saved_builds VALUES (?, 1, 1, 'tank', 0, '1')",
                (identity,))
            self.db.execute(
                "INSERT INTO import_changes VALUES (?, 'sample:1', NULL, NULL, NULL, "
                "'ready', 0, 250)", (identity,))

    def decide(self, *decisions, note=None):
        reviews = Reviews(self.directory)
        for item in decisions:
            reviews.record(item)
        if note:
            reviews.set_note("counter-a", note)

    def state(self):
        """Everything a backup is about, independent of numbers given by the database."""
        rows = checking.rows_of(self.db)
        names = {row["id"]: row["name"] for row in rows["profiles"]}
        imports = {row["id"]: names[row["profile_id"]] for row in rows["imports"]}
        found = []
        for table, lines in rows.items():
            for row in lines:
                row = dict(row)
                if table == "profiles":
                    del row["id"]
                if table in ("drafts", "arena_battles", "arena_guide"):
                    del row["id"]
                if table == "imports":
                    del row["id"]
                if "profile_id" in row:
                    row["profile_id"] = names[row["profile_id"]]
                if "import_id" in row:
                    row["import_id"] = imports[row["import_id"]]
                if table == "app_settings":
                    owner = checking.profile_of_setting(row["key"])
                    if owner:
                        row["key"] = owner[0] + names[owner[1]]
                    if row["key"] == "last_profile_id":
                        row["value"] = names.get(int(row["value"]))
                found.append((table, json.dumps(row, sort_keys=True)))
        reviews = Reviews(self.directory)
        return (sorted(found), [d.to_dict() for d in reviews.decisions], reviews.notes)

    def close(self):
        self.db.close()


@pytest.fixture
def install(tmp_path):
    made = []

    def _install(name="here"):
        one = Install(tmp_path / name)
        made.append(one)
        return one

    yield _install
    for one in made:
        one.close()


def backup_of(source, path):
    create_backup(source.db, source.directory, path, now=datetime(2026, 3, 4, 5, 6))
    return path


def members(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def rewrite(path, changes, *, honest=True):
    """The same backup with other members, and, if honest, a description that fits them."""
    found = members(path) | changes
    found = {name: data for name, data in found.items() if data is not None}
    if honest:
        stated = json.loads(found["backup.json"])
        stated["files"] = {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                           for name, data in found.items() if name != "backup.json"}
        found["backup.json"] = json.dumps(stated).encode()
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in found.items():
            archive.writestr(name, data)


def database_bytes(path, script="", version=SCHEMA_VERSION, pragmas=()):
    """A database of our format, changed by a script, as bytes."""
    path.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as db:
        for migration in MIGRATIONS[:version]:
            for statement in _statements(migration.read_text(encoding="utf-8")):
                db.execute(statement)
        db.execute(f"PRAGMA user_version = {version}")
        for pragma in pragmas:
            db.execute(f"PRAGMA {pragma}")
        db.executescript(script)
        db.commit()
    return path.read_bytes()


# ---------------------------------------------------------------- making one


def test_the_table_list_covers_the_whole_schema(install):
    db = install().db
    present = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")} - {"sqlite_sequence"}
    assert present == set(checking.TABLES)


def test_the_settings_of_a_profile_are_all_known():
    from draftiqe7.stats import rank
    from draftiqe7.ui import draft_page, library_page, profile_stats

    keys = [draft_page.STATISTICS_OF.format(7), library_page.FILTERS.format(7),
            rank._key(7), profile_stats._key(7)]
    assert [checking.profile_of_setting(key)[1] for key in keys] == [7, 7, 7, 7]


def test_a_backup_says_what_is_in_it(install, tmp_path):
    here = install()
    here.fill()
    here.decide(decision(), note="seen it")
    contents = create_backup(here.db, here.directory, tmp_path / "a.draftiqe7-backup")
    (profile,) = contents.profiles
    assert (profile.name, profile.heroes, profile.ready, profile.playstyles) == ("Alex", 2, 1, 2)
    assert (profile.drafts, profile.results, profile.notes, profile.gear) == (2, 1, 2, 1)
    assert profile.arena == 1 and "1 Arena result" in contents.lines[0]
    assert (contents.decisions, contents.review_notes) == (1, 1)
    assert contents == present_contents(here.db, here.directory)
    assert "Alex: 2 heroes (1 ready), 2 playstyles, 2 drafts" in contents.lines[0]
    read = read_backup(tmp_path / "a.draftiqe7-backup")
    assert read.contents == contents and read.database_format == SCHEMA_VERSION
    assert read.app_version and read.made and read.name == "a.draftiqe7-backup"


def test_a_backup_never_holds_keys_game_data_pictures_statistics_or_logs(install, tmp_path):
    here = install()
    here.fill()
    here.decide(decision())
    for name in ("access/key.txt", "hero_data/heroes.json", "hero_data/portraits/x.png",
                 "statistics/s.json", "logs/app.log", "updates/state.json",
                 "own_pictures/y.png"):
        path = here.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("SECRET-MARKER")
    path = backup_of(here, tmp_path / "a.draftiqe7-backup")
    found = members(path)
    assert set(found) == {"backup.json", "user.db", "knowledge/reviews.json"}
    assert all(b"SECRET-MARKER" not in data for data in found.values())


def test_what_was_deleted_is_not_in_the_file(install, tmp_path):
    here = install()
    number = here.fill("Gone person")
    here.fill("Stays")
    here.profiles.delete(number)
    path = backup_of(here, tmp_path / "a.draftiqe7-backup")
    assert b"Gone person" not in members(path)["user.db"]


def test_a_backup_cannot_be_written_into_the_apps_own_data(install, tmp_path):
    here = install()
    here.fill()
    before = here.state()
    for target in (here.directory / "user.db", here.directory / "knowledge" / "x",
                   here.directory / "x.draftiqe7-backup"):
        with pytest.raises(BackupFileError, match="app's own data"):
            create_backup(here.db, here.directory, target)
    link = tmp_path / "link"
    try:
        link.symlink_to(here.directory, target_is_directory=True)
    except OSError:
        pass  # Windows without the right to make links
    else:
        with pytest.raises(BackupFileError, match="app's own data"):
            create_backup(here.db, here.directory, link / "user.db")
    assert here.state() == before


@pytest.mark.parametrize("break_at", ["_snapshot", "read_backup", "_sync"])
def test_a_failed_backup_leaves_the_earlier_file_and_nothing_else(
        install, tmp_path, monkeypatch, break_at):
    here = install()
    here.fill()
    folder = tmp_path / "stick"
    folder.mkdir()
    target = folder / "a.draftiqe7-backup"
    target.write_bytes(b"the earlier backup")

    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(files, break_at, fail)
    with pytest.raises(BackupFileError, match="disk full"):
        create_backup(here.db, here.directory, target)
    assert [path.name for path in folder.iterdir()] == ["a.draftiqe7-backup"]
    assert target.read_bytes() == b"the earlier backup"


def test_unreadable_reviews_stop_the_backup(install, tmp_path):
    here = install()
    here.fill()
    (here.directory / REVIEWS_FILE).mkdir(parents=True)  # cannot be opened as a file
    with pytest.raises(BackupFileError, match="could not be opened"):
        create_backup(here.db, here.directory, tmp_path / "a.draftiqe7-backup")


# ---------------------------------------------------------------- putting it back


def test_restored_on_a_clean_account_everything_is_the_same(install, tmp_path):
    here = install()
    here.fill("Alex")
    here.fill("Sam")
    here.decide(decision(), decision("synergy-b", Verdict.REJECTED), note="a note")
    path = backup_of(here, tmp_path / "a.draftiqe7-backup")

    clean = install("clean")
    clean.profiles.create("My profile")  # what the app makes at its first start
    result = restore(clean.db, clean.directory, read_backup(path), Mode.REPLACE)
    assert clean.state() == here.state()
    assert result.names == ("Alex", "Sam")
    assert [p.id for p in clean.profiles.list()] == [p.id for p in here.profiles.list()]
    assert clean.settings.get("restore_commit") is None
    assert not (clean.directory / restoring.JOURNAL).exists()
    clean.profiles.create("Next")  # numbers go on
    assert clean.db.execute("PRAGMA foreign_key_check").fetchone() is None


def test_the_safety_copy_brings_back_what_was_there(install, tmp_path):
    other = install("other")
    other.fill("Other")
    other.decide(decision("synergy-b"))
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    here.fill("Mine")
    here.decide(decision(), note="mine")
    before = here.state()

    result = restore(here.db, here.directory, read_backup(path), Mode.REPLACE)
    assert here.state() == other.state()
    assert result.safety_copy.parent == safety_folder(here.directory)
    restore(here.db, here.directory, read_backup(result.safety_copy), Mode.REPLACE)
    assert here.state() == before


def test_added_profiles_get_new_numbers_and_unique_names(install, tmp_path):
    other = install("other")
    other.fill("Alex")
    other.decide(decision("synergy-b"))
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    mine = here.fill("alex")
    here.decide(decision(), note="mine")
    here.settings.set("window_geometry", "AAAA")
    before = here.state()

    backup = read_backup(path)
    assert restore(here.db, here.directory, backup, Mode.ADD).names == ("Alex (restored)",)
    assert restore(here.db, here.directory, backup, Mode.ADD).names == ("Alex (restored 2)",)
    names = [profile.name for profile in here.profiles.list()]
    assert names == ["alex", "Alex (restored 2)", "Alex (restored)"]
    new = next(p.id for p in here.profiles.list() if p.name == "Alex (restored)")
    assert new != mine
    assert here.profiles.roster(new) == here.profiles.roster(mine)
    assert here.profiles.playstyles(new) == here.profiles.playstyles(mine)
    assert len(here.drafts.history(new)) == 1 and here.drafts.running(new)
    assert here.drafts.may_learn(new)
    assert here.settings.get(f"rank:{new}") == '{"chosen": "champion"}'
    assert here.settings.get("window_geometry") == "AAAA"  # settings of this PC stay
    assert here.settings.get("last_profile_id") == str(mine)
    assert Reviews(here.directory).decisions == [decision()]  # and its reviews
    assert [line for line in here.state()[0] if "restored" not in line[1]] == before[0]


def test_adding_takes_the_reviews_where_there_are_none(install, tmp_path):
    other = install("other")
    other.fill()
    other.decide(decision(), note="theirs")
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    restore(here.db, here.directory, read_backup(path), Mode.ADD)
    assert Reviews(here.directory).notes == {"counter-a": "theirs"}


def test_a_backup_without_reviews_loses_none_here(install, tmp_path):
    other = install("other")
    other.fill("Other")
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    here.decide(decision())
    restore(here.db, here.directory, read_backup(path), Mode.REPLACE)
    assert Reviews(here.directory).decisions == [decision()]


def test_damaged_reviews_here_are_kept_beside(install, tmp_path):
    other = install("other")
    other.fill()
    other.decide(decision("synergy-b"))
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    (here.directory / REVIEWS_FILE).parent.mkdir()
    (here.directory / REVIEWS_FILE).write_text("broken{")
    restore(here.db, here.directory, read_backup(path), Mode.REPLACE)
    assert Reviews(here.directory).decisions == [decision("synergy-b")]
    assert (here.directory / "knowledge" / "reviews.damaged-1.json").read_text() == "broken{"


@pytest.mark.parametrize("version", range(1, SCHEMA_VERSION))
def test_an_older_format_is_upgraded_on_a_copy(install, tmp_path, version):
    old = database_bytes(tmp_path / "old.db", "INSERT INTO profiles (name, name_key) "
                         "VALUES ('Early', 'early'); INSERT INTO profile_heroes (profile_id, "
                         "hero_id, readiness) VALUES (1, 'sample:1', 'ready');", version)
    path = tmp_path / "user.db.v1.bak"  # a plain copy, as the app itself makes them
    path.write_bytes(old)
    backup = read_backup(path)
    assert backup.database_format == version and backup.made is None
    assert backup.contents.profiles[0].heroes == 1
    assert path.read_bytes() == old  # the player's file is untouched
    here = install()
    restore(here.db, here.directory, backup, Mode.REPLACE)
    assert here.profiles.roster(1)["sample:1"].readiness is Readiness.READY
    assert here.db.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)


def test_the_copy_saved_without_a_key_can_be_restored(install, tmp_path):
    from draftiqe7.ui.access_dialog import copy_profiles

    here = install()
    here.fill()
    copy_profiles(here.db, tmp_path / "profiles.db")
    clean = install("clean")
    restore(clean.db, clean.directory, read_backup(tmp_path / "profiles.db"), Mode.REPLACE)
    assert clean.state()[0] == here.state()[0]


def test_only_the_newest_safety_copies_are_kept(install, tmp_path, monkeypatch):
    monkeypatch.setattr(restoring, "KEPT_COPIES", 3)
    here = install()
    here.fill()
    backup = read_backup(backup_of(here, tmp_path / "a.draftiqe7-backup"))
    made = [restore(here.db, here.directory, backup, Mode.REPLACE,
                    now=datetime(2026, 1, 1, 0, 0, n)).safety_copy for n in range(5)]
    assert sorted(safety_folder(here.directory).iterdir()) == sorted(made[2:])


# ---------------------------------------------------------------- failures while restoring


class Failing:
    """The connection of the app, failing at a chosen statement or at the commit."""

    def __init__(self, db, at):
        self._db, self._at = db, at

    def __getattr__(self, name):
        return getattr(self._db, name)

    def _check(self, text):
        if self._at in text:
            raise sqlite3.OperationalError("disk I/O error")

    def execute(self, sql, *args):
        self._check(sql)
        return self._db.execute(sql, *args)

    def executemany(self, sql, *args):
        self._check(sql)
        return self._db.executemany(sql, *args)

    def commit(self):
        self._check("COMMIT")
        return self._db.commit()

    def __enter__(self):
        return self._db.__enter__()

    def __exit__(self, *error):
        return self._db.__exit__(*error)


def two_installs(install, tmp_path, reviews_here=True):
    other = install("other")
    other.fill("Other")
    other.decide(decision("synergy-b"))
    path = backup_of(other, tmp_path / "a.draftiqe7-backup")
    here = install()
    here.fill("Mine")
    if reviews_here:
        here.decide(decision(), note="mine")
    return here, other, read_backup(path)


def leftovers(directory):
    found = {path.name for path in directory.rglob("*")}
    return found & {"restore.journal.json", "reviews.restoring.json",
                    "reviews.before-restore.json"}


@pytest.mark.parametrize("at", [
    "BEGIN", "DELETE FROM app_settings", "DELETE FROM profiles", "INSERT INTO profiles",
    "INSERT INTO imported_gear", "INSERT INTO import_changes", "INSERT INTO app_settings",
    "INSERT OR REPLACE", "COMMIT"])
@pytest.mark.parametrize("reviews_here", [True, False])
def test_a_failure_at_any_step_changes_nothing(install, tmp_path, at, reviews_here):
    here, _, backup = two_installs(install, tmp_path, reviews_here)
    before = here.state()
    with pytest.raises(BackupFileError, match="as before"):
        restore(Failing(here.db, at), here.directory, backup, Mode.REPLACE)
    assert here.state() == before
    assert not leftovers(here.directory)
    assert not here.db.in_transaction
    assert here.settings.get("restore_commit") is None


@pytest.mark.parametrize("at", ["INSERT INTO profiles", "INSERT INTO imports", "COMMIT"])
def test_a_failure_while_adding_changes_nothing(install, tmp_path, at):
    here, _, backup = two_installs(install, tmp_path, reviews_here=False)
    before = here.state()
    with pytest.raises(BackupFileError):
        restore(Failing(here.db, at), here.directory, backup, Mode.ADD)
    assert here.state() == before and not leftovers(here.directory)


@pytest.mark.parametrize("fail_at", [1, 2])
def test_a_reviews_file_that_cannot_be_moved_changes_nothing(
        install, tmp_path, monkeypatch, fail_at):
    here, _, backup = two_installs(install, tmp_path)
    before = here.state()
    real, calls = os.replace, []

    def replace_file(source, target):
        if "reviews" in str(source) and str(target).endswith(".json"):
            calls.append(source)
            if len(calls) == fail_at:
                raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(restoring.os, "replace", replace_file)
    monkeypatch.setattr(restoring, "_safety_copy", lambda *_: tmp_path / "safety")
    with pytest.raises(BackupFileError, match="in use"):
        restore(here.db, here.directory, backup, Mode.REPLACE)
    monkeypatch.setattr(restoring.os, "replace", real)
    assert here.state() == before and not leftovers(here.directory)


def test_without_a_safety_copy_nothing_is_restored(install, tmp_path):
    here, _, backup = two_installs(install, tmp_path)
    before = here.state()
    safety_folder(here.directory).write_text("in the way")
    with pytest.raises(BackupFileError, match="nothing was changed"):
        restore(here.db, here.directory, backup, Mode.REPLACE)
    assert here.state() == before


def test_an_empty_backup_replaces_nothing(install, tmp_path):
    here, _, backup = two_installs(install, tmp_path)
    empty = replace(backup, rows=backup.rows | {"profiles": []})
    with pytest.raises(BackupFileError, match="no profile"):
        restore(here.db, here.directory, empty, Mode.REPLACE)


class Stop(BaseException):
    """The program or the PC stops: nothing after it runs."""


@pytest.mark.parametrize("moment", ["before_commit", "after_commit", "between_files"])
@pytest.mark.parametrize("reviews_here", [True, False])
def test_a_restore_cut_off_is_ended_at_the_next_start(
        install, tmp_path, monkeypatch, moment, reviews_here):
    here, other, backup = two_installs(install, tmp_path, reviews_here)
    before = here.state()

    def stop(*_):
        raise Stop

    with monkeypatch.context() as patch:
        db = here.db
        if moment == "after_commit":
            patch.setattr(restoring, "_finish", stop)
        else:
            patch.setattr(restoring, "_undo", stop)  # nothing gets cleaned up
            if moment == "before_commit":
                class Cut(Failing):
                    def commit(self):
                        raise Stop

                    def rollback(self):
                        pass

                db = Cut(here.db, "never")
            else:
                real = os.replace

                def cut(source, target):
                    if str(source).endswith("reviews.restoring.json"):
                        raise Stop
                    real(source, target)

                patch.setattr(restoring.os, "replace", cut)
        with pytest.raises(Stop):
            restore(db, here.directory, backup, Mode.REPLACE)
    # The program is gone; whatever was not committed is gone with its connection.
    here.db.close()
    here.db = open_database(here.directory / "user.db")
    here.profiles, here.drafts = ProfileRepository(here.db), DraftRepository(here.db)
    here.settings = AppSettings(here.db)

    said = finish_interrupted_restore(here.db, here.directory)
    if moment == "after_commit":
        assert "completed" in said and here.state() == other.state()
    else:
        assert "undone" in said and here.state() == before
    assert not leftovers(here.directory)
    assert here.settings.get("restore_commit") is None
    assert finish_interrupted_restore(here.db, here.directory) is None


def test_an_unreadable_note_about_a_restore_does_not_stop_the_app(install):
    here = install()
    (here.directory / restoring.JOURNAL).write_text("{")
    assert "cannot be read" in finish_interrupted_restore(here.db, here.directory)


# ---------------------------------------------------------------- hostile and damaged files


@pytest.fixture
def good(install, tmp_path):
    here = install("source")
    here.fill()
    here.decide(decision())
    return backup_of(here, tmp_path / "good.draftiqe7-backup")


def refused(path, match=""):
    with pytest.raises(BackupFileError, match=match or None):
        read_backup(path)


@pytest.mark.parametrize("content", [b"", b"PK\x03\x04", b"not a backup", os.urandom(3000),
                                     b"SQLite format 3\x00" + os.urandom(3000)])
def test_other_files_are_refused(tmp_path, content):
    (tmp_path / "x").write_bytes(content)
    refused(tmp_path / "x")


def test_a_missing_file_or_a_folder_is_refused(tmp_path):
    refused(tmp_path / "none", "no such file")
    refused(tmp_path, "no such file")


def test_a_cut_off_or_flipped_backup_is_refused(good):
    whole = good.read_bytes()
    for length in (10, len(whole) // 2, len(whole) - 30):
        good.write_bytes(whole[:length])
        refused(good)
    for place in range(40, len(whole) - 100, len(whole) // 25):
        flipped = bytearray(whole)
        flipped[place] ^= 0xFF
        good.write_bytes(flipped)
        try:
            read = read_backup(good)
        except BackupFileError:
            continue
        assert read.contents.profiles[0].name == "Alex"  # a byte nothing depends on


def test_a_changed_member_is_noticed(good):
    rewrite(good, {"knowledge/reviews.json": b'{"schema_version": 1}'}, honest=False)
    refused(good, "not as it was written")


@pytest.mark.parametrize("name", ["../user.db", "/etc/passwd", "access/key.txt",
                                  "knowledge\\reviews.json", "extra"])
def test_members_of_other_names_are_refused(good, tmp_path, name):
    rewrite(good, {name: b"x"})
    refused(good)
    assert not (tmp_path / "user.db").exists()


def test_missing_parts_are_refused(good):
    whole = good.read_bytes()
    for name in ("backup.json", "user.db"):
        good.write_bytes(whole)
        rewrite(good, {name: None}, honest=False)
        refused(good)
    good.write_bytes(whole)
    rewrite(good, {"knowledge/reviews.json": None}, honest=False)
    refused(good, "part is missing")


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_a_member_given_twice_is_refused(good):
    with zipfile.ZipFile(good, "a") as archive:
        archive.writestr("user.db", b"another")
    refused(good)


@pytest.mark.parametrize("change,match", [
    ({"format": 2}, "newer version"), ({"format": "1"}, "damaged"),
    ({"product": "other"}, "damaged"), ({"files": []}, "damaged"), ({"made": 1}, "damaged")])
def test_the_description_is_checked(good, change, match):
    stated = json.loads(members(good)["backup.json"]) | change
    rewrite(good, {"backup.json": json.dumps(stated).encode()}, honest=False)
    refused(good, match)


def test_a_member_larger_than_allowed_is_refused_however_small_it_is_packed(
        good, monkeypatch):
    monkeypatch.setitem(files._LIMITS, "user.db", 10_000)
    with zipfile.ZipFile(good) as archive:
        content = {name: archive.read(name) for name in archive.namelist()}
    content["user.db"] = b"\0" * 1_000_000
    with zipfile.ZipFile(good, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in content.items():
            archive.writestr(name, data)
    refused(good, "too large")


def test_a_file_larger_than_allowed_is_not_even_read(good, monkeypatch):
    monkeypatch.setattr(files, "MAX_FILE", 100)
    refused(good, "too large")


@pytest.mark.parametrize("script,match", [
    ("CREATE TABLE extra (x);", "not a DRAFTIQ"),
    ("DROP TABLE app_settings;", "not a DRAFTIQ"),
    ("CREATE VIEW spy AS SELECT 1;", "not a DRAFTIQ"),
    ("CREATE TRIGGER t AFTER INSERT ON profiles BEGIN DELETE FROM drafts; END;",
     "not a DRAFTIQ"),
    ("ALTER TABLE profiles ADD COLUMN extra TEXT DEFAULT '--';", "not a DRAFTIQ"),
    ("INSERT INTO profiles (name, name_key) VALUES ('  ', 'x');", "no usable name"),
    ("INSERT INTO profiles (name, name_key) VALUES ('A', 'x'), ('a', 'y');", "rule|same"),
    ("INSERT INTO profiles (id, name, name_key) VALUES (-4, 'A', 'a');", "impossible number"),
    ("INSERT INTO profiles (id, name, name_key) VALUES (9223372036854775000, 'A', 'a');",
     "number"),
    ("INSERT INTO profiles (name, name_key) VALUES ('A', 'a'); INSERT INTO profile_heroes "
     "(profile_id, hero_id, readiness, speed) VALUES (1, 'h', 'ready', 'fast');", "speed"),
    ("INSERT INTO profiles (name, name_key) VALUES ('A', 'a'); INSERT INTO profile_heroes "
     "(profile_id, hero_id, readiness) VALUES (9, 'h', 'ready');", "damaged"),
    ("INSERT INTO profiles (name, name_key) VALUES ('A', x'00ff');", "usable text"),
])
def test_a_foreign_or_changed_database_is_refused(good, tmp_path, script, match):
    rewrite(good, {"user.db": database_bytes(tmp_path / "bad.db", script)})
    refused(good, match)


@pytest.mark.parametrize("script", [
    "INSERT INTO profile_heroes VALUES (1, 'h', 'maybe', 0, NULL);",
    "INSERT INTO profile_heroes VALUES (1, 'h', 'ready', 7, NULL);",
    "INSERT INTO profile_heroes VALUES (1, 'h', 'ready', 0, -1);",
])
def test_rows_that_break_a_rule_of_the_schema_are_refused(good, tmp_path, script):
    data = database_bytes(
        tmp_path / "bad.db", "INSERT INTO profiles (name, name_key) VALUES ('A', 'a');" + script,
        pragmas=("ignore_check_constraints = ON",))
    rewrite(good, {"user.db": data})
    refused(good, "damaged")


def test_unreadable_words_of_an_import_are_refused(good, tmp_path):
    script = ("INSERT INTO profiles (name, name_key) VALUES ('A', 'a'); INSERT INTO imports "
              "(profile_id, format, imported) VALUES (1, 'f', 'd'); INSERT INTO imported_gear "
              "(import_id, place, slot, enhance, main_stat) VALUES (1, 1, 'ring', 1, 'luck');")
    rewrite(good, {"user.db": database_bytes(tmp_path / "bad.db", script)})
    refused(good, "not readable")


@pytest.mark.parametrize("script", [
    """INSERT INTO arena_battles (profile_id, fought, defense, team, result) VALUES
       (1, '2026-01-02 03:04', '["a", "b", "c"]', '["a", "b", "c", "d"]', 'won')""",
    """INSERT INTO arena_guide (profile_id, entered, defense, team, win_rate, matches) VALUES
       (1, '2026-01-02', '["a", "b", "c", "d"]', '["a", "a", "c", "d"]', 500, 10)""",
    """INSERT INTO arena_weeks VALUES (1, 'some week', 1, 1)""",
    """INSERT INTO arena_defenses VALUES (1, '{"a": 1}')""",
])
def test_unreadable_arena_entries_are_refused(good, tmp_path, script):
    changed = database_bytes(tmp_path / "x.db", "INSERT INTO profiles (name, name_key) VALUES "
                             f"('A', 'a'); {script};")
    rewrite(good, {"user.db": changed})
    with pytest.raises(BackupFileError, match="about the Arena"):
        read_backup(good)


def test_a_newer_database_is_refused(good, tmp_path):
    data = database_bytes(tmp_path / "new.db",
                          pragmas=(f"user_version = {SCHEMA_VERSION + 1}",))
    rewrite(good, {"user.db": data})
    refused(good, "newer version")


def test_damaged_reviews_in_a_backup_are_refused(good):
    for data in (b"{", b"[]", b'{"schema_version": 9, "decisions": [], "notes": {}}'):
        rewrite(good, {"knowledge/reviews.json": data})
        refused(good, "damaged")


def test_settings_that_would_stop_the_app_are_left_out(good, tmp_path):
    script = ("INSERT INTO profiles (name, name_key) VALUES ('A', 'a'); "
              "INSERT INTO app_settings VALUES ('window_geometry', 'ä'), "
              "('last_profile_id', '²'), ('rank:1', '[[[['), ('stats_filters:1', '7'), "
              "('rank:99', '{}'), ('restore_commit', 'x'), ('advice_folded', '1');")
    rewrite(good, {"user.db": database_bytes(tmp_path / "s.db", script)})
    read = read_backup(good)
    assert [row["key"] for row in read.rows["app_settings"]] == ["advice_folded"]
    assert read.remarks == ("4 damaged setting(s) are left out.",)


def test_an_account_read_by_the_importer_survives_backup_and_restore(install, tmp_path):
    """The app's own imports must pass the checks, whatever the file held."""
    import account_files
    from draftiqe7.account.model import Choices, Speeds
    from draftiqe7.account.preview import make_preview
    from draftiqe7.account.reading import parse_account
    from draftiqe7.db.builds import ImportRepository
    from draftiqe7.models.hero import parse_catalog
    from hero_datasets import dataset, hero

    catalog = parse_catalog(dataset(hero(1), hero(2)))
    here = install()
    number = here.profiles.create("Importer").id
    account = parse_account(account_files.content(account_files.account()))[1]
    preview = make_preview(account, catalog, {})
    choices = Choices(add=frozenset({"sample:1", "sample:2"}), speeds=Speeds.FILL_GAPS)
    ImportRepository(here.db).apply(number, preview, choices)
    path = backup_of(here, tmp_path / "a.draftiqe7-backup")

    clean = install("clean")
    restore(clean.db, clean.directory, read_backup(path), Mode.REPLACE)
    before, after = ImportRepository(here.db), ImportRepository(clean.db)
    assert after.latest(number).account == before.latest(number).account
    assert after.latest(number).hero_ids == before.latest(number).hero_ids
    assert after.undo_plan(number) == before.undo_plan(number)
