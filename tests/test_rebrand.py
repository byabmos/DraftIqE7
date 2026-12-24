"""The rename to DRAFTIQᴱ⁷ must not lose or overwrite anything already saved."""

import os
import sqlite3
import struct
from pathlib import Path

import pytest
from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMessageBox

from draftiqe7 import migration
from draftiqe7.__main__ import main
from draftiqe7.branding import ASSETS, ICON, PRODUCT, SLUG
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.migration import OldAppRunningError, migrate_legacy_data
from hero_datasets import load_sample_catalog
from draftiqe7.paths import data_dir, legacy_data_dir
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parent.parent


def old_install(folder: Path) -> None:
    """Data as a build from before the rename would have left it."""
    (folder / "logs").mkdir(parents=True)
    connection = open_database(folder / "user.db")
    repo = ProfileRepository(connection)
    profile = repo.create("Main")
    repo.set_readiness(profile.id, "sample:1", Readiness.BUILT)
    repo.set_speed(profile.id, "sample:1", 231)
    repo.set_unavailable(profile.id, "sample:1", True)
    repo.set_include_built(profile.id, True)
    repo.set_playstyles(profile.id, [Playstyle.CONTROL])
    AppSettings(connection).set("theme", "light")
    connection.close()
    (folder / "logs" / "app.log").write_text("old log line\n", encoding="utf-8")
    (folder / "user.db.v1.bak").write_bytes(b"old backup")


def contents(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def dump(path: Path) -> list[str]:
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def test_all_saved_data_arrives_and_the_old_folder_is_untouched(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old_install(old)
    new.mkdir()
    before = contents(old)

    assert migrate_legacy_data(old, new)

    assert dump(new / "user.db") == dump(old / "user.db")
    assert (new / "logs" / "app.log").read_text(encoding="utf-8") == "old log line\n"
    assert (new / "user.db.v1.bak").read_bytes() == b"old backup"
    assert contents(old) == before
    assert not (new / "user.db.part").exists()


def test_newer_data_is_never_overwritten(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old_install(old)
    new.mkdir()
    (new / "user.db").write_bytes(b"current data")
    assert not migrate_legacy_data(old, new)
    assert (new / "user.db").read_bytes() == b"current data"


def test_nothing_to_copy_on_a_fresh_pc(tmp_path):
    assert not migrate_legacy_data(tmp_path / "old", tmp_path)
    assert not (tmp_path / "old").exists()


def test_a_running_old_app_stops_the_copy(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old_install(old)
    new.mkdir()
    lock = QLockFile(str(old / "app.lock"))
    assert lock.tryLock(0)
    try:
        with pytest.raises(OldAppRunningError):
            migrate_legacy_data(old, new)
    finally:
        lock.unlock()
    assert not (new / "user.db").exists()


def test_an_interrupted_copy_is_done_again(tmp_path, monkeypatch):
    old, new = tmp_path / "old", tmp_path / "new"
    old_install(old)
    new.mkdir()
    real = os.replace

    def fail(*args):
        raise OSError("power cut")

    monkeypatch.setattr(migration.os, "replace", fail)
    with pytest.raises(OSError):
        migrate_legacy_data(old, new)
    assert not (new / "user.db").exists()
    monkeypatch.setattr(migration.os, "replace", real)
    assert migrate_legacy_data(old, new)
    assert dump(new / "user.db") == dump(old / "user.db")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A user's data root, with no folder chosen by hand."""
    for name in ("DRAFTIQE7_DATA_DIR", "ABMOS_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path


def test_first_start_after_the_rename_shows_the_old_choices(pc):
    old_install(pc / "AbmosRTACoach")
    assert main(run_event_loop=False) == 0
    connection = open_database(pc / SLUG / "user.db")
    try:
        window = MainWindow(connection, load_sample_catalog())
        assert window.profiles.currentText() == "Main"
        assert window.roster_page.speed["sample:1"].value() == 231
        assert AppSettings(connection).get("theme") == "light"  # carried over, unused
        window.deleteLater()
    finally:
        connection.close()
    assert "Copied saved data" in (pc / SLUG / "logs" / "app.log").read_text(encoding="utf-8")


def test_unreadable_old_data_is_reported_not_replaced_by_an_empty_roster(pc, monkeypatch):
    (pc / "AbmosRTACoach").mkdir()
    (pc / "AbmosRTACoach" / "user.db").write_bytes(b"not a database" * 100)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: shown.append(args))
    assert main(run_event_loop=False) == 1
    assert shown and not (pc / SLUG / "user.db").exists()
    assert (pc / "AbmosRTACoach" / "user.db").read_bytes() == b"not a database" * 100


def test_data_folders_and_a_hand_picked_folder(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    assert data_dir(env, "win32") == tmp_path / "DraftIqE7"
    assert legacy_data_dir(env, "win32") == tmp_path / "AbmosRTACoach"
    for name in ("DRAFTIQE7_DATA_DIR", "ABMOS_DATA_DIR"):
        chosen = {name: str(tmp_path / "x")}
        assert data_dir(chosen, "win32") == tmp_path / "x"
        assert legacy_data_dir(chosen, "win32") is None


def test_the_window_and_icons_carry_the_new_brand(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, load_sample_catalog())
    assert window.windowTitle() == PRODUCT == "DRAFTIQᴱ⁷"
    assert not window.windowIcon().isNull() and not QIcon(str(ICON)).pixmap(32, 32).isNull()
    window.deleteLater()
    connection.close()
    reserved, kind, count = struct.unpack("<HHH", (ASSETS / "icon.ico").read_bytes()[:6])
    assert (reserved, kind) == (0, 1) and count >= 4


CREDIT = "Created and developed by Abmos."


def test_the_old_name_remains_only_where_compatibility_needs_it():
    allowed = {"branding.py", "migration.py", "paths.py", "privacy.py"}
    for path in (ROOT / "src" / "draftiqe7").rglob("*"):
        if path.suffix in {".py", ".json", ".sql", ".svg"} and path.name not in allowed:
            text = path.read_text(encoding="utf-8")
            if path.name == "about_section.py":  # the developer's name, wished by the owner
                assert text.count(CREDIT) == 1
                text = text.replace(CREDIT, "")
            assert "abmos" not in text.lower(), path
    for name in ("build_windows.bat", "pyproject.toml"):
        assert "abmos" not in (ROOT / name).read_text(encoding="utf-8").lower()
