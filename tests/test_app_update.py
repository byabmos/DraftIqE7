"""The app updates itself from a folder (T24). Keys are made for one test only, the folders
are temporary, the installers are invented bytes, and no installer is ever started."""

import hashlib
import json
import os
import sys
import threading
from datetime import date
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from draftiqe7 import __main__, __version__
from draftiqe7.access import public_keys
from draftiqe7.app_update import files, service
from draftiqe7.app_update.files import ARGUMENTS, Ready, Stopped, fetch, look
from draftiqe7.app_update.notice import (
    CHANNEL,
    MAX_INSTALLER,
    NOTICE,
    Notice,
    UpdateProblem,
    from_content,
    installer_name,
    numbers,
    read_notice,
    to_content,
    version_of,
)
from draftiqe7.app_update.service import SETTING, AppUpdate
from draftiqe7.backup import BackupFileError, read_backup, restoring, safety_folder
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings
from draftiqe7.models.hero import NO_DATA
from draftiqe7.roster import Readiness
from draftiqe7.ui.main_window import MainWindow
from coach_world import CATALOG
from test_access_keys import Owner
from test_draft_ui import type_heroes

DAY = date(2026, 12, 30)
PROGRAM = b"MZ sample installer " * 5000
OLD, NEW = "0.9.1", "0.9.2"
HUGE = 64 * 1024 * 1024  # against what is stated; Windows really needs the space


def notice(version=NEW, program=PROGRAM, changes="Sample change."):
    return Notice(version, DAY, len(program), hashlib.sha256(program).hexdigest(), changes)


@pytest.fixture
def owner():
    return Owner()


@pytest.fixture
def shared(tmp_path, owner):
    """The update folder, and a way to put a version into it."""
    folder = tmp_path / "shared"
    folder.mkdir()

    def publish(version=NEW, number=7, program=PROGRAM, by=owner, **facts):
        content = json.loads(to_content(notice(version, program))) | facts
        (folder / NOTICE).write_bytes(by.file(CHANNEL, number, json.dumps(content).encode()))
        (folder / installer_name(version)).write_bytes(program)
        return folder

    publish.folder = folder
    return publish


def see(folder, owner, seen=0, version=OLD, stop=None):
    return look(folder, owner.keys, version, seen, stop or threading.Event())


# ---------------------------------------------------------------- the notice


def test_a_notice_comes_back_as_it_was_written():
    made = notice(changes="Faster.\nNew heroes ᴱ⁷")
    assert from_content(to_content(made)) == made
    assert version_of(made.file) == NEW


@pytest.mark.parametrize("name", [
    "../DraftIqE7-Setup-0.9.2.exe", "..\\DraftIqE7-Setup-0.9.2.exe", "C:\\x.exe", "C:x.exe",
    "/tmp/DraftIqE7-Setup-0.9.2.exe", "\\\\pc\\share\\DraftIqE7-Setup-0.9.2.exe",
    "DraftIqE7-Setup-0.9.2.exe:stream", "DraftIqE7-Setup-0.9.3.exe", "other.exe", "", None, 5])
def test_only_the_name_that_belongs_to_the_version_is_taken(name):
    """So no notice can point to another place, whoever has signed it."""
    with pytest.raises(ValueError):
        from_content(json.dumps(json.loads(to_content(notice())) | {"file": name}).encode())


@pytest.mark.parametrize("change", [
    {"version": "0.9.2/../x"}, {"version": "0.9.2-beta"}, {"version": 1}, {"version": "٠.٩.٢"},
    {"size": 0}, {"size": -1}, {"size": True}, {"size": "9"}, {"size": MAX_INSTALLER + 1},
    {"sha256": "A" * 64}, {"sha256": "ab"}, {"sha256": None}, {"date": "never"}, {"date": 5},
    {"changes": "x" * 2001}, {"changes": "a\x00b"}, {"changes": ["a"]}, {"changes": None},
    {"more": 1}])
def test_a_notice_with_wrong_facts_is_refused(change):
    with pytest.raises(ValueError):
        from_content(json.dumps(json.loads(to_content(notice())) | change).encode())


@pytest.mark.parametrize("content", [b"", b"[]", b"1", b"\xff", b"[" * 100_000, b"{}"])
def test_what_is_no_notice_is_refused(content):
    with pytest.raises(ValueError):
        from_content(content)


def test_versions_are_compared_as_numbers():
    assert numbers("0.10.0") > numbers("0.9.9") and numbers("1.0") == numbers("1.0.0")
    assert version_of("DraftIqE7-Setup-..exe") is None and version_of("setup.exe") is None


def test_no_other_signed_file_passes_for_a_notice(owner):
    """The purpose is part of what is signed."""
    content = to_content(notice())
    for channel in ("knowledge", "rules", "revoked-keys"):
        with pytest.raises(UpdateProblem, match="something else"):
            read_notice(owner.file(channel, 7, content), owner.keys)
        renamed = json.loads(owner.file(channel, 7, content)) | {"channel": CHANNEL}
        with pytest.raises(UpdateProblem, match="changed"):
            read_notice(json.dumps(renamed).encode(), owner.keys)


# ---------------------------------------------------------------- looking into the folder


def test_a_newer_complete_and_signed_version_is_found(shared, owner):
    found = see(shared(), owner)
    assert found.notice == notice() and found.number == 7


@pytest.mark.parametrize("version", ["0.9.1", "0.9.0", "0.8.12"])
def test_an_equal_or_older_version_is_never_offered(shared, owner, version):
    found = see(shared(version), owner)
    assert found.notice is None and "nothing to update" in found.words and not found.warning


def test_a_notice_signed_by_someone_else_is_not_used(shared, owner):
    found = see(shared(by=Owner()), owner)
    assert found.notice is None and found.warning and "changed" in found.words
    assert found.number == 0


def test_a_repeated_old_notice_is_not_used_but_the_same_one_is(shared, owner):
    folder = shared("0.9.3", number=7)
    assert see(folder, owner, seen=7).notice is not None
    found = see(folder, owner, seen=8)
    assert found.notice is None and "already seen" in found.words and found.number == 8


@pytest.mark.parametrize("damage", ["missing", "cut", "longer", "swapped", "link", "folder"])
def test_an_installer_that_is_not_the_signed_one_is_not_offered(shared, owner, damage, tmp_path):
    folder = shared()
    installer = folder / installer_name(NEW)
    installer.unlink()
    if damage == "cut":  # still being synchronised
        installer.write_bytes(PROGRAM[:-1])
    elif damage == "longer":
        installer.write_bytes(PROGRAM + b"x")
    elif damage == "swapped":
        installer.write_bytes(PROGRAM[::-1])
    elif damage == "folder":
        installer.mkdir()
    elif damage == "link":
        (tmp_path / "elsewhere.exe").write_bytes(PROGRAM)
        link(installer, tmp_path / "elsewhere.exe")
    found = see(folder, owner)
    assert found.notice is None and found.warning and "not used" in found.words


def link(path, target):
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("this account may not make links")


def test_a_notice_that_is_a_link_is_not_used(shared, owner, tmp_path):
    folder = shared()
    (folder / NOTICE).replace(tmp_path / "elsewhere.json")
    link(folder / NOTICE, tmp_path / "elsewhere.json")
    assert "is a link" in see(folder, owner).words


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no such files here")
def test_a_file_that_never_ends_is_not_even_opened(shared, owner):
    folder = shared()
    (folder / NOTICE).unlink()
    os.mkfifo(folder / NOTICE)
    assert see(folder, owner).notice is None


def test_a_huge_notice_is_read_only_to_the_limit(shared, owner):
    folder = shared()
    with (folder / NOTICE).open("wb") as file:
        file.truncate(HUGE)
    assert "too large" in see(folder, owner).words


def test_a_huge_installer_is_not_read_at_all(shared, owner, monkeypatch):
    folder = shared()
    with (folder / installer_name(NEW)).open("wb") as file:
        file.truncate(HUGE)
    monkeypatch.setattr(files, "_check", lambda *_: pytest.fail("it was read"))
    assert see(folder, owner).notice is None


def test_a_folder_that_is_gone_or_empty_is_told_apart(tmp_path, owner):
    assert "cannot be reached" in see(tmp_path / "gone", owner).words
    assert "no notice" in see(tmp_path, owner).words


def test_looking_leaves_the_folder_as_it_was(shared, owner):
    folder = shared()
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}
    see(folder, owner)
    assert before == {path.name: (path.read_bytes(), path.stat().st_mtime_ns)
                      for path in folder.iterdir()}


# ---------------------------------------------------------------- the copy


def take(folder, own, stop=None, say=lambda done: None):
    return fetch(folder, notice(), own, stop or threading.Event(), say)


def test_the_copy_is_complete_and_nothing_else_is_left(shared, tmp_path):
    heard, own = [], tmp_path / "own"
    ready = take(shared(), own, say=heard.append)
    assert ready.path.read_bytes() == PROGRAM and heard[-1] == len(PROGRAM)
    assert list(own.iterdir()) == [ready.path]


def test_a_file_swapped_after_the_offer_is_not_kept(shared, owner, tmp_path):
    folder = shared()
    assert see(folder, owner).notice
    (folder / installer_name(NEW)).write_bytes(PROGRAM[::-1])
    with pytest.raises(UpdateProblem, match="not the one the owner signed"):
        take(folder, tmp_path / "own")
    assert list((tmp_path / "own").iterdir()) == []


def test_the_copy_itself_is_checked_and_not_only_what_was_read(shared, tmp_path, monkeypatch):
    """As if the disk had stored something else."""
    folder, real = shared(), files._open

    def spoil(path):
        if path.suffix == ".part":
            path.write_bytes(PROGRAM[::-1])
        return real(path)

    monkeypatch.setattr(files, "_open", spoil)
    with pytest.raises(UpdateProblem):
        take(folder, tmp_path / "own")
    assert list((tmp_path / "own").iterdir()) == []


def test_a_growing_file_is_cut_off_at_the_stated_size(shared, tmp_path):
    folder, heard = shared(), []
    with (folder / installer_name(NEW)).open("wb") as file:
        file.truncate(HUGE)
    with pytest.raises(UpdateProblem):
        take(folder, tmp_path / "own", say=heard.append)
    assert not heard


def test_a_folder_that_goes_away_and_a_full_disk_are_explained(shared, tmp_path, monkeypatch):
    with pytest.raises(UpdateProblem, match="any more"):
        take(tmp_path / "gone", tmp_path / "own")
    monkeypatch.setattr(files.os, "fsync", lambda _: (_ for _ in ()).throw(OSError(28, "full")))
    with pytest.raises(UpdateProblem, match="free space"):
        take(shared(), tmp_path / "own")
    assert list((tmp_path / "own").iterdir()) == []


def test_stopping_leaves_no_copy(shared, tmp_path):
    stop = threading.Event()
    stop.set()
    with pytest.raises(Stopped):
        take(shared(), tmp_path / "own", stop)
    assert list((tmp_path / "own").iterdir()) == []


@pytest.fixture
def started(monkeypatch):
    """What would have been started."""
    calls = []
    monkeypatch.setattr(files.subprocess, "Popen",
                        lambda command, **how: calls.append((command, how)))
    return calls


def test_the_installer_is_started_silently_and_without_our_own_settings(
        shared, tmp_path, started, monkeypatch):
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "old parts")
    ready = take(shared(), tmp_path / "own")
    ready.start()
    [(command, how)] = started
    assert command == [str(ready.path), "/SILENT", "/NORESTART", "/OPENAGAIN=1"]
    assert "_PYI_APPLICATION_HOME_DIR" not in how["env"] and how["env"]["PATH"]


@pytest.mark.parametrize("change", ["swapped", "gone", "link"])
def test_a_copy_changed_before_the_start_is_not_started(shared, tmp_path, started, change):
    ready = take(shared(), tmp_path / "own")
    ready.path.unlink()
    if change == "swapped":
        ready.path.write_bytes(PROGRAM[::-1])
    elif change == "link":
        (tmp_path / "other.exe").write_bytes(b"MZ other")
        link(ready.path, tmp_path / "other.exe")
    with pytest.raises(UpdateProblem):
        ready.start()
    assert not started


@pytest.mark.skipif(sys.platform != "win32", reason="Windows holds the file, others do not")
def test_windows_lets_nobody_change_the_copy_while_it_is_checked_and_started(tmp_path):
    path = tmp_path / "sample.exe"
    path.write_bytes(PROGRAM)
    with files._held(path) as file:
        assert file.read() == PROGRAM == path.read_bytes()
        with pytest.raises(PermissionError):
            path.write_bytes(b"other")
        with pytest.raises(PermissionError):
            path.unlink()
    path.unlink()


def test_the_installer_script_opens_the_app_again_only_when_the_app_asks():
    script = (__main__.Path(__file__).resolve().parent.parent / "installer" / "draftiqe7.iss"
              ).read_text(encoding="utf-8-sig")
    assert "Flags: nowait skipifnotsilent; Check: OpenAgain" in script
    assert "ExpandConstant('{param:OPENAGAIN|0}') = '1'" in script
    assert "/OPENAGAIN=1" in ARGUMENTS and "/SUPPRESSMSGBOXES" not in ARGUMENTS


# ---------------------------------------------------------------- beside the screen


class World:
    def __init__(self, directory, owner):
        self.directory, self.owner = directory, owner
        self.db = open_database(directory / "user.db")
        self.settings = AppSettings(self.db)
        self.drafting, self.obstacle, self.left = False, None, 0

    def app(self, version=OLD, keys=None):
        update = AppUpdate(
            self.directory, self.db, self.settings, in_draft=lambda: self.drafting,
            prepare=lambda: self.obstacle, version=version,
            keys=self.owner.keys if keys is None else keys)

        def leave():
            self.left += 1

        update.leave.connect(leave)
        return update


@pytest.fixture
def world(tmp_path, owner):
    (tmp_path / "data").mkdir()
    world = World(tmp_path / "data", owner)
    yield world
    world.db.close()


def settle(update):
    if update._thread is not None:
        update._thread.join(20)
        update._empty()


def test_a_version_is_offered_copied_and_handed_over_after_a_safety_copy(world, shared):
    update = world.app()
    update.use_folder(shared())
    assert update.looking and not update.offered
    settle(update)
    assert update.offered and update.offer == notice()
    update.update_now()
    settle(update)
    assert world.left == 1 and update.ready.path.read_bytes() == PROGRAM
    [copy] = safety_folder(world.directory).glob("before-update-*")
    assert read_backup(copy).contents is not None


def test_nothing_named_or_no_public_key_means_no_look(world, shared, monkeypatch):
    monkeypatch.setattr(service.files, "look", lambda *_: pytest.fail("it looked"))
    update = world.app()
    update.look()
    assert update._thread is None and not update.words
    world.settings.set(SETTING, str(shared()))
    update = world.app(keys=())
    update.look()
    assert update._thread is None and "not set up" in update.unusable


def test_a_damaged_list_of_public_keys_is_said(world, monkeypatch, tmp_path):
    monkeypatch.setattr(public_keys, "FILE", tmp_path / "gone.json")
    update = AppUpdate(world.directory, world.db, world.settings)
    assert "missing" in update.unusable


def test_during_a_draft_nothing_is_looked_for_or_shown(world, shared):
    world.drafting = True
    update = world.app()
    update.use_folder(shared())
    assert update._thread is None and update.waiting
    world.drafting = False
    update._look_around()
    settle(update)
    assert update.offered
    world.drafting = True
    update._look_around()
    assert not update.offered
    world.drafting = False
    update._look_around()
    assert update.offered


def test_a_draft_begun_while_copying_is_not_cut_off(world, shared):
    update = world.app()
    update.use_folder(shared())
    settle(update)
    update.update_now()
    world.drafting = True
    settle(update)
    assert not world.left and update.ready is None and update.copied is None
    update._look_around()
    world.drafting = False
    update._look_around()
    assert update.offered and not update.failure


def test_later_is_quiet_until_the_next_start(world, shared):
    update = world.app()
    update.use_folder(shared())
    settle(update)
    update.later()
    assert not update.offered and update.offer
    again = world.app()
    again.look()
    settle(again)
    assert again.offered


def test_a_failed_step_is_explained_and_can_be_tried_again(world, shared, monkeypatch):
    folder, update = shared(), world.app()
    update.use_folder(folder)
    settle(update)
    (folder / installer_name(NEW)).write_bytes(PROGRAM[::-1])
    update.update_now()
    settle(update)
    assert "not the one the owner signed" in update.failure and update.offered

    shared()
    world.obstacle = "Your note could not be saved."
    update.update_now()
    settle(update)
    assert update.failure == "Your note could not be saved"

    world.obstacle = None
    with monkeypatch.context() as patch:
        def full(*_, **__):
            raise BackupFileError("The disk is full")
        patch.setattr(restoring, "create_backup", full)
        update.update_now()
        settle(update)
    assert "The disk is full" in update.failure and not world.left and update.ready is None
    update.update_now()
    settle(update)
    assert world.left == 1


def test_an_older_notice_is_refused_at_a_later_start(world, shared):
    update = world.app()
    update.use_folder(shared("0.9.4", number=9))
    settle(update)
    shared("0.9.3", number=8)
    again = world.app()
    again.look()
    settle(again)
    assert again.offer is None and "already seen" in again.words


def test_an_installer_that_did_not_finish_is_mentioned(world, shared):
    update = world.app()
    update.use_folder(shared())
    settle(update)
    update.update_now()
    settle(update)
    again = world.app()  # still the old version
    again.start()
    assert not list((world.directory / files.FOLDER).glob("*.exe"))  # the old copy is gone
    again.look()
    settle(again)
    assert "did not finish" in again.failure
    done = world.app(version=NEW)
    done.look()
    settle(done)
    assert done.offer is None and not done.failure


def test_a_folder_that_never_answers_holds_up_nothing(world, monkeypatch):
    """The window, stopping and closing go on while the thread is stuck."""
    release = threading.Event()
    monkeypatch.setattr(service.files, "look", lambda *_: release.wait(20))
    update = world.app()
    try:
        update.use_folder(world.directory / "slow")
        QTest.qWait(150)
        assert update.looking and not update.offered
        update.use_folder(None)
        assert not update.looking and update.folder is None
        update.close()
    finally:
        release.set()


def test_an_open_question_is_not_closed_over(world, shared, monkeypatch):
    update = world.app()
    update.use_folder(shared())
    settle(update)
    monkeypatch.setattr(service, "QApplication", SimpleNamespace(
        activeModalWidget=lambda: True, activePopupWidget=lambda: None))
    update.update_now()
    settle(update)
    assert not world.left
    monkeypatch.undo()
    update._look_around()
    assert world.left == 1


# ---------------------------------------------------------------- in the window


@pytest.fixture
def window(tmp_path, owner, monkeypatch):
    file = tmp_path / "public_keys.json"
    file.write_text(json.dumps({"format": 1, "keys": [owner.public]}))
    monkeypatch.setattr(public_keys, "FILE", file)
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, CATALOG, tmp_path)
    window.app_update.version = OLD
    window.show()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def parts(window):
    from draftiqe7.ui.app_update import AppUpdatePanel, AppUpdateStrip
    return window.findChild(AppUpdatePanel), window.findChild(AppUpdateStrip)


def test_the_folder_is_named_in_the_settings_and_the_strip_offers(window, shared, monkeypatch):
    panel, strip = parts(window)
    window.show_updates()
    assert window.updates_section.isAncestorOf(panel) and strip.isHidden()
    assert "No update folder" in panel.named.text() and panel.forget_button.isHidden()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *_: str(shared())))
    panel.choose_button.click()
    settle(window.app_update)
    assert strip.isVisible() and NEW in strip.notice.text()
    assert "Sample change." in strip.notice.text() and "Sample change." in panel.state.text()
    strip.later_button.click()
    assert strip.isHidden()
    panel.look_button.click()
    settle(window.app_update)
    assert strip.isVisible()
    # The folder may hold a name, so a picture for a report shows a grey bar there.
    window.settings_page.scroll.ensureWidgetVisible(panel.named)
    corner = panel.named.mapTo(window, panel.named.rect().center())
    ratio = window.screenshot().devicePixelRatio()
    colour = window.screenshot().toImage().pixelColor(
        round(corner.x() * ratio), round(corner.y() * ratio))
    assert colour.name() == "#808080"
    panel.forget_button.click()
    assert strip.isHidden() and window.settings.get(SETTING) == ""


def test_update_now_closes_the_window(window, shared):
    _, strip = parts(window)
    window.app_update.use_folder(shared())
    settle(window.app_update)
    strip.update_button.click()
    assert "Copying" in strip.notice.text() and strip.later_button.text() == "Cancel"
    settle(window.app_update)
    assert not window.isVisible() and window.app_update.ready is not None


def test_the_strip_leaves_a_draft_alone(window, shared):
    _, strip = parts(window)
    window.app_update.use_folder(shared())
    settle(window.app_update)
    window._repo.set_readiness(window.current_profile_id(), "sample:1", Readiness.READY)
    window.tabs.setCurrentWidget(window.draft_page)
    type_heroes(window.draft_page, 1)
    assert window.draft_page.draft.actions
    window.app_update._look_around()
    assert strip.isHidden()
    window.draft_page.undo_button.click()
    window.app_update._look_around()
    assert strip.isVisible()


def test_cancel_stops_the_copy(window, shared):
    _, strip = parts(window)
    window.app_update.use_folder(shared())
    settle(window.app_update)
    strip.update_button.click()
    strip.later_button.click()
    assert strip.isHidden() and window.isVisible() and window.app_update._thread is None


def test_without_a_public_key_the_settings_say_so(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, NO_DATA, tmp_path)
    try:
        panel, strip = parts(window)
        assert "not set up" in panel.state.text() and not panel.choose_button.isEnabled()
        assert strip.isHidden()
    finally:
        window.close()
        window.deleteLater()
        connection.close()


# ---------------------------------------------------------------- closing and starting


@pytest.fixture
def program(tmp_path, monkeypatch):
    """The whole program, with a window that wants to start an installer at once."""
    directory = tmp_path / "data"
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(directory))
    windows = []

    class Eager(MainWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            windows.append(self)
            self.first = len(windows) == 1

        def start_updates(self):
            """The last step before the event loop. A clock started earlier could run out
            before the loop on a busy machine, and then nothing would ever end it."""
            QTimer.singleShot(0, self, self.end)

        def end(self):
            if self.first:
                self.app_update.ready = windows.ready
            self.close()

    class Windows(list):
        ready = None

    windows = Windows()
    monkeypatch.setattr(__main__, "MainWindow", Eager)
    return SimpleNamespace(directory=directory, windows=windows)


def test_the_installer_starts_after_everything_is_closed(program, tmp_path, monkeypatch):
    seen = []

    class Installer:
        def start(self):
            lock = __main__.QLockFile(str(program.directory / "app.lock"))
            seen.append(lock.tryLock(0))  # the app no longer counts as running
            lock.unlock()

    program.windows.ready = Installer()
    assert __main__.main() == 0
    assert seen == [True] and len(program.windows) == 1


def test_if_the_installer_cannot_start_the_app_opens_again(program, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: said.append(a[2])))

    class Installer:
        def start(self):
            raise UpdateProblem("The installer could not be started (blocked)")

    program.windows.ready = Installer()
    assert __main__.main() == 0
    assert len(program.windows) == 2
    [text] = said
    assert "blocked" in text and __version__ in text and "Your data is as it was" in text
    assert QApplication.instance() is not None


def test_a_checked_copy_is_what_the_program_would_start(shared, tmp_path, started):
    ready = take(shared(), tmp_path / "own")
    assert __main__._start_installer(Ready(ready.path, ready.notice), None, False) == 0
    assert len(started) == 1
