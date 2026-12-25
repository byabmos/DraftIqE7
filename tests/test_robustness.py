"""Failures found in the M1/M2 audit."""

import sqlite3
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from PySide6.QtWidgets import QInputDialog, QMessageBox

from draftiqe7.__main__ import main
from draftiqe7.db import database
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.models.hero import CatalogError, parse_catalog
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.playstyle_page import StyleCards
from hero_datasets import load_sample_catalog

SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture
def messages(monkeypatch):
    shown = []
    for kind in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *args: shown.append(args[2]))
    return shown


@pytest.fixture
def window(tmp_path):
    connection = open_database(tmp_path / "user.db")
    connection.execute("PRAGMA busy_timeout = 20")
    main_window = MainWindow(connection, load_sample_catalog())
    yield main_window
    main_window.deleteLater()
    connection.close()


@pytest.fixture
def locked(tmp_path, window):
    """Another program holds the write lock: reads work, saves fail."""
    other = sqlite3.connect(tmp_path / "user.db")
    other.execute("BEGIN IMMEDIATE")
    yield
    other.rollback()
    other.close()


def test_failed_readiness_save_is_reported_and_not_shown_as_saved(window, locked, messages):
    combo = window.roster_page.readiness["sample:1"]
    combo.setCurrentIndex(1)
    assert len(messages) == 1 and "not saved" in messages[0]
    assert combo.currentData() is None


def test_failed_playstyle_save_is_reported_and_reverted(window, locked, messages):
    cards = StyleCards(window._repo)
    cards.show_profile(window.current_profile_id())
    cards.boxes[Playstyle.CONTROL].setChecked(True)
    assert len(messages) == 1
    assert not cards.boxes[Playstyle.CONTROL].isChecked()


def test_failed_include_built_save_is_reverted(window, locked, messages):
    window.roster_page.include_built.setChecked(True)
    assert len(messages) == 1
    assert not window.roster_page.include_built.isChecked()


def test_closing_while_locked_does_not_raise(window, locked):
    assert window.close()


def test_unreadable_saved_value_shows_a_message_instead_of_crashing(
    tmp_path, monkeypatch, messages
):
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    connection = open_database(tmp_path / "user.db")
    profile = ProfileRepository(connection).create("Player")
    connection.execute("PRAGMA ignore_check_constraints = 1")
    with connection:
        connection.execute(
            "INSERT INTO profile_heroes (profile_id, hero_id, readiness) VALUES (?, 'sample:1', '?')",
            (profile.id,),
        )
    connection.close()
    assert main(run_event_loop=False) == 1
    assert len(messages) == 1


def test_second_copy_is_refused_and_lock_is_released_afterwards(tmp_path, monkeypatch, messages):
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            textwrap.dedent(
                f"""
                import sys
                from PySide6.QtCore import QLockFile
                lock = QLockFile({str(tmp_path / "app.lock")!r})
                assert lock.tryLock(0)
                print("locked", flush=True)
                sys.stdin.read()
                """
            ),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "locked"
        assert main(run_event_loop=False) == 1
        assert "already open" in messages[0]
        assert not (tmp_path / "user.db").exists()
    finally:
        holder.communicate(timeout=30)
    assert main(run_event_loop=False) == 0
    assert main(run_event_loop=False) == 0


def test_two_processes_creating_the_database_at_once(tmp_path):
    script = textwrap.dedent(
        """
        import sys
        from draftiqe7.db.database import open_database
        print("ready", flush=True)
        sys.stdin.readline()
        open_database(sys.argv[1]).close()
        """
    )
    for attempt in range(5):
        processes = [
            subprocess.Popen(
                [sys.executable, "-c", script, str(tmp_path / f"{attempt}.db")],
                env={"PYTHONPATH": str(SRC), "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(2)
        ]
        for process in processes:
            assert process.stdout.readline().strip() == "ready"
        for process in processes:
            process.stdin.write("go\n")
            process.stdin.flush()
        for process in processes:
            _, errors = process.communicate(timeout=30)
            assert process.returncode == 0, errors


def test_upgrade_keeps_a_copy_of_the_old_database(tmp_path, monkeypatch):
    path = tmp_path / "user.db"
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:1])
        patch.setattr(database, "SCHEMA_VERSION", 1)
        connection = open_database(path)
        repo = ProfileRepository(connection)
        repo.set_readiness(repo.create("Player").id, "sample:1", Readiness.READY)
        connection.close()
    assert list(tmp_path.glob("*.bak")) == []  # a brand new database needs no copy

    open_database(path).close()
    backup = sqlite3.connect(tmp_path / "user.db.v1.bak")
    assert backup.execute("PRAGMA user_version").fetchone()[0] == 1
    assert backup.execute("SELECT readiness FROM profile_heroes").fetchone()[0] == "ready"
    backup.close()


def test_every_profile_choice_stays_with_its_profile_after_restart(tmp_path):
    path = tmp_path / "user.db"
    connection = open_database(path)
    window = MainWindow(connection, load_sample_catalog())
    page = window.roster_page
    page.readiness["sample:1"].setCurrentIndex(1)
    page.speed["sample:1"].setValue(150)
    page.show_hero("sample:1")
    page.set_aside.setChecked(True)
    page.include_built.setChecked(True)
    window.create_profile("Second")
    assert not page.include_built.isChecked()
    assert page.speed["sample:1"].value() == 0
    assert not page.set_aside.isChecked()
    page.readiness["sample:1"].setCurrentIndex(2)
    page.speed["sample:1"].setValue(99)
    window.close()
    window.deleteLater()
    connection.close()

    connection = open_database(path)
    repo = ProfileRepository(connection)
    first, second = sorted(repo.list(), key=lambda profile: profile.id)
    a, b = repo.roster(first.id)["sample:1"], repo.roster(second.id)["sample:1"]
    assert (a.speed, a.unavailable, first.include_built) == (150, True, True)
    assert (b.speed, b.unavailable, second.include_built) == (99, False, False)
    assert AppSettings(connection).get("last_profile_id") == str(second.id)
    connection.close()


@pytest.mark.parametrize(
    "extra",
    [{"name": "Real Looking Name"}, {"element": "Fire"}, {"hero_class": "Knight"}],
)
def test_sample_data_cannot_look_like_real_data(extra):
    hero = {"id": "sample:1", "name": "Sample Hero A", "element": None,
            "hero_class": None, "source": "sample", **extra}
    data = {
        "schema_version": 4, "dataset_kind": "sample", "data_version": "1",
        "updated": "2026-01-01", "heroes": [hero],
        "elements": [e for e in [hero["element"]] if e],
        "classes": [c for c in [hero["hero_class"]] if c],
        "sources": [{"id": "sample", "name": "s", "attribution": "a"}],
    }
    with pytest.raises(CatalogError, match="Sample"):
        parse_catalog(data)


def test_app_starts_with_networking_disabled(tmp_path, monkeypatch):
    import socket

    def no_network(*args, **kwargs):
        raise AssertionError("the app tried to use the network")

    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    assert main(run_event_loop=False) == 0


def test_failed_profile_buttons_are_reported(window, monkeypatch, messages, tmp_path):
    window.create_profile("Second")
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Third", True))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    other = sqlite3.connect(tmp_path / "user.db")
    other.execute("BEGIN IMMEDIATE")
    try:
        window._ask_new()
        window._ask_rename()
        window._ask_delete()
    finally:
        other.rollback()
        other.close()
    assert len(messages) == 3
    assert [window.profiles.itemText(i) for i in range(window.profiles.count())] == [
        "My profile",
        "Second",
    ]


@pytest.fixture
def lock_out(tmp_path, window):
    """Another program blocks reading as well as writing."""
    opened = []

    def _lock():
        other = sqlite3.connect(tmp_path / "user.db")
        other.execute("BEGIN EXCLUSIVE")
        opened.append(other)

    yield _lock
    for other in opened:
        other.rollback()
        other.close()


def test_screen_reverts_even_when_it_cannot_be_reread(window, lock_out, messages):
    cards = StyleCards(window._repo)
    cards.show_profile(window.current_profile_id())
    lock_out()
    combo = window.roster_page.readiness["sample:1"]
    combo.setCurrentIndex(1)
    box = cards.boxes[Playstyle.CONTROL]
    box.setChecked(True)
    assert len(messages) == 2
    assert combo.currentData() is None
    assert not box.isChecked()


def test_failed_profile_switch_stays_on_the_previous_profile(window, lock_out, messages):
    window.create_profile("Second")
    window.roster_page.readiness["sample:1"].setCurrentIndex(1)
    lock_out()
    window.profiles.setCurrentIndex(window.profiles.findText("My profile"))
    assert len(messages) == 1
    assert window.profiles.currentText() == "Second"
    assert window.roster_page.readiness["sample:1"].currentData() == Readiness.READY.value
