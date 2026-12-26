"""Asking for the key, and what goes on working without one (M13A)."""

import logging
import os
import sqlite3
import subprocess
import sys
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from draftiqe7.access.checking import FOLDER, Access, State
from draftiqe7.access.signed import SignedFileError
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.logging_setup import setup_logging
from draftiqe7.ui import access_dialog
from draftiqe7.ui.access_dialog import AccessDialog, AccessPanel, allow_access, copy_profiles
from draftiqe7.ui.report_dialog import ReportDialog
from test_access_keys import TODAY, Clock, Owner


@pytest.fixture
def owner():
    return Owner()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def access(tmp_path, owner, clock):
    return Access(tmp_path, public_keys=owner.keys, today=clock)


@pytest.fixture
def connection(tmp_path):
    connection = open_database(tmp_path / "user.db")
    ProfileRepository(connection).create("Secret Squad")
    yield connection
    connection.close()


@pytest.fixture
def said(monkeypatch):
    messages = []
    for kind in ("warning", "information"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(
            lambda _parent, _title, text, *_: messages.append(text)))
    return messages


def with_dialog(action):
    """Do something in the dialog that `allow_access` opens, then close it."""
    def act():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, AccessDialog)
        try:
            action(dialog)
        finally:
            dialog.close()  # does nothing once a key was accepted

    QTimer.singleShot(0, act)


def names(path):
    copy = sqlite3.connect(path)
    try:
        return [name for name, in copy.execute("SELECT name FROM profiles")]
    finally:
        copy.close()


def test_without_public_keys_nobody_is_asked(tmp_path, connection):
    assert allow_access(tmp_path, connection, access=Access(tmp_path, public_keys=()))


def test_the_key_is_asked_for_once(tmp_path, connection, access, owner):
    def enter(dialog):
        assert dialog.code.text() == access.check().code and not dialog.use.isEnabled()
        dialog.entry.setPlainText(owner.key(dialog.code.text()))
        dialog.use.click()

    with_dialog(enter)
    assert allow_access(tmp_path, connection, access=access)
    assert allow_access(tmp_path, connection, access=access)  # would wait here if it asked


def test_closing_without_a_key_does_not_open_the_app(tmp_path, connection, access):
    with_dialog(lambda dialog: None)
    assert not allow_access(tmp_path, connection, access=access)
    assert [profile.name for profile in ProfileRepository(connection).list()] == ["Secret Squad"]


@pytest.mark.parametrize("state, words", [
    (State.WRONG_PC, "another installation"), (State.CHANGED, "was changed"),
    (State.EXPIRED, "ended on"), (State.REVOKED, "has revoked"), (State.DAMAGED, "not a complete")])
def test_each_refusal_says_why(access, owner, state, words):
    dialog = AccessDialog(access)
    code = dialog.code.text()
    key = owner.key(code)
    if state == State.REVOKED:
        access.install_list(owner.file())
    text = {
        State.WRONG_PC: owner.key(Access(access._folder / "other", public_keys=owner.keys)
                                  .check().code),
        State.CHANGED: Owner().key(code),
        State.EXPIRED: owner.key(code, TODAY - timedelta(days=1), made=TODAY - timedelta(days=9)),
        State.REVOKED: key,
        State.DAMAGED: key[:40],
    }[state]
    dialog.entry.setPlainText(text)
    dialog.use.click()
    assert words in dialog.notice.text() and dialog.notice.accessibleName() == dialog.notice.text()
    assert not dialog.result()


def test_with_a_refused_key_backup_report_and_a_new_key_work(
        tmp_path, connection, access, owner, clock, monkeypatch, said):
    """The heart of "profiles are never locked away"."""
    setup_logging(tmp_path / "logs")
    code = access.check().code
    access.enter(owner.key(code, TODAY))
    clock.today = TODAY + timedelta(days=1)
    saved = {}

    def save_report(dialog):
        dialog.next_button.click()
        assert dialog.save_to(tmp_path / "report.zip")
        saved["report"] = True

    monkeypatch.setattr(ReportDialog, "exec", save_report)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_: (str(tmp_path / "copy.db"), "")))

    def act(dialog):
        assert "ended on" in dialog.notice.text()
        dialog.back_up.click()
        dialog.report.click()
        dialog.entry.setPlainText(owner.key(code, id="e" * 12))
        dialog.use.click()

    with_dialog(act)
    assert allow_access(tmp_path, connection, access=access)
    assert names(tmp_path / "copy.db") == ["Secret Squad"]
    assert saved["report"] and "saved" in said[0]
    with zipfile.ZipFile(tmp_path / "report.zip") as archive:
        text = "".join(archive.read(name).decode() for name in archive.namelist())
    assert "Access check: expired" in text
    for private in (code, "Secret Squad", "Anna", "DE7K1"):
        assert private not in text
    for handler in list(logging.getLogger("draftiqe7").handlers):
        logging.getLogger("draftiqe7").removeHandler(handler)
        handler.close()


def test_a_library_that_does_not_load_leaves_backup_and_report(tmp_path, owner):
    """In its own process, from the first import on. Without keys the app must just open."""
    script = """
import sys
for name in ("cryptography", "cryptography.hazmat.primitives.asymmetric.ed25519"):
    sys.modules[name] = None  # importing it fails
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from draftiqe7.access import public_keys
from draftiqe7.db.database import open_database
from draftiqe7.ui.access_dialog import allow_access
app, folder = QApplication([]), Path(sys.argv[1])
connection = open_database(folder / "user.db")
public_keys.FILE = folder / "public_keys.json"
public_keys.FILE.write_text('{"format": 1, "keys": []}')
print("empty", allow_access(folder, connection))
public_keys.FILE.write_text('{"format": 1, "keys": ["%s"]}' % sys.argv[2])

def look():
    dialog = app.activeModalWidget()
    print(dialog.notice.text(), dialog.back_up.isVisible(), dialog.report.isVisible())
    dialog.close()

QTimer.singleShot(0, look)
print("set up", allow_access(folder, connection))
connection.close()
"""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=str(Path(access_dialog.__file__).parents[2]))
    result = subprocess.run([sys.executable, "-c", script, str(tmp_path), owner.public],
                            env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "empty True" in result.stdout and "set up False" in result.stdout
    assert "cannot be loaded" in result.stdout and "True True" in result.stdout


def test_a_copy_that_fails_is_explained_and_leaves_nothing(tmp_path, connection, monkeypatch, said):
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_: (str(tmp_path / "missing" / "copy.db"), "")))
    access_dialog._ask_copy(connection, None)
    assert "not saved" in said[0]
    before = (tmp_path / "user.db").read_bytes()
    with pytest.raises(OSError, match="itself"):
        copy_profiles(connection, tmp_path / "user.db")
    assert (tmp_path / "user.db").read_bytes() == before
    assert not list(tmp_path.glob("*.part"))


def test_a_key_file_and_a_list_file_are_both_understood(tmp_path, access, owner):
    dialog = AccessDialog(access)
    key = owner.key(dialog.code.text())
    (tmp_path / "list.json").write_bytes(owner.file(content=b'{"revoked": []}'))
    dialog.read_file(tmp_path / "list.json")
    assert "up to date" in dialog.notice.text() and not dialog.result()
    (tmp_path / "key.txt").write_text("\ufeff" + key + "\r\n", encoding="utf-8")
    dialog.read_file(tmp_path / "key.txt")
    assert dialog.result() and access.check().opens


def test_a_wrong_file_is_refused(tmp_path, access, owner):
    dialog = AccessDialog(access)
    access.install_list(owner.file(number=5))
    for content, words in ((owner.file(number=4), "older"), (b"{broken", "not a signed file"),
                           (b"\x00\xff" * 90_000, "not a complete")):
        (tmp_path / "file").write_bytes(content)
        dialog.read_file(tmp_path / "file")
        assert words in dialog.notice.text(), dialog.notice.text()
    dialog.read_file(tmp_path / "missing")
    assert "could not be read" in dialog.notice.text()


def test_the_panel_for_the_settings_shows_the_key(access, owner):
    unused = AccessPanel(Access(access._folder.parent, public_keys=()))
    assert "not set up" in unused.text.text() and unused.button.isHidden()
    access.enter(owner.key(access.check().code, TODAY))
    panel = AccessPanel(access)
    assert "Anna" in panel.text.text() and "24 December 2026" in panel.text.text()
    assert not panel.button.isHidden()
    (access._folder / "revoked.json").write_bytes(b"broken")
    panel.refresh()
    assert "Anna" in panel.text.text() and "revoked keys on this PC is damaged" in panel.text.text()
    assert "newest list" in AccessDialog(access).notice.text()
    access.install_list(owner.file())
    panel.refresh()
    assert "revoked" in panel.text.text()


def test_the_dialog_is_named_for_screen_readers_and_fits_small_screens(access):
    dialog = AccessDialog(access, None, lambda parent: None, lambda parent: None)
    assert dialog.code.accessibleName() and dialog.entry.accessibleName()
    for button in (dialog.copy, dialog.open_file, dialog.back_up, dialog.report,
                   dialog.close_button, dialog.use):
        assert button.text()
    size = dialog.minimumSizeHint()
    assert size.width() <= 1000 and size.height() <= 640
    dialog.copy.click()
    assert QApplication.clipboard().text() == dialog.code.text()


def test_nothing_is_opened_when_the_folder_cannot_be_used(tmp_path, connection, owner):
    (tmp_path / FOLDER).write_text("in the way")
    broken = Access(tmp_path, public_keys=owner.keys)
    with_dialog(lambda dialog: None)
    assert not allow_access(tmp_path, connection, access=broken)
    with pytest.raises(SignedFileError):
        broken.install_list(owner.file())
