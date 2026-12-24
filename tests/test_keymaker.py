"""The owner's key maker (M13A), against the app's own check. Key pairs are made per test."""

import json
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "keymaker"))

from draftiqe7.access.checking import REVOKED, Access, State  # noqa: E402
from draftiqe7.access.keys import new_code  # noqa: E402
from draftiqe7.access.public_keys import parse_public_keys  # noqa: E402
from draftiqe7.access.signed import OlderFileError, read_signed  # noqa: E402
from draftiqe7.app_update.files import look  # noqa: E402
from draftiqe7_keymaker import vault  # noqa: E402
from draftiqe7_keymaker.maker import PRIVATE, REGISTER, KeyMaker, default_folder  # noqa: E402
from draftiqe7_keymaker.vault import KeyMakerError, WrongPassphrase  # noqa: E402

PASSPHRASE = "sample words for tests only"
OTHER = "quite different sample words"


@pytest.fixture(autouse=True)
def quick_passphrases(monkeypatch):
    """The real cost is meant to be slow. One test below uses it."""
    monkeypatch.setattr(vault, "COST", 2**4)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 24, 12, 0)

    def __call__(self):
        return self.now

    def today(self):
        return self.now.date()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def maker(tmp_path, clock):
    maker = KeyMaker(tmp_path / "maker", clock)
    maker.create(PASSPHRASE)
    return maker


@pytest.fixture
def pc(tmp_path, clock):
    """An installation of the app that has the maker's public keys."""
    def make(maker, name="pc", old=True):
        keys = parse_public_keys(maker.public_file(old))
        return Access(tmp_path / name, public_keys=keys, today=clock.today)
    return make


def everything_in(folder):
    return b"".join(path.read_bytes() for path in folder.rglob("*") if path.is_file())


# ---------------------------------------------------------------- keys

def test_a_key_from_the_maker_opens_exactly_one_installation(maker, pc):
    one, two = pc(maker, "one"), pc(maker, "two")
    issued = maker.issue(one.check().code.lower().replace("-", " "), "  Anna's   laptop ")
    assert issued.key.name == "Anna's laptop"
    assert one.enter(issued.text).state == State.VALID
    assert two.enter(issued.text).state == State.WRONG_PC


def test_an_end_date_is_kept(maker, pc, clock):
    app = pc(maker)
    until = clock.today() + timedelta(days=5)
    assert app.enter(maker.issue(app.check().code, "Anna", until).text).opens
    clock.now += timedelta(days=6)
    assert app.check().state == State.EXPIRED


@pytest.mark.parametrize("code, name, days", [
    ("typed wrong", "Anna", None), (None, "", None), (None, " \n", None), (None, "x" * 61, None),
    (None, "tab\x07", None), (None, "Anna", -1)])
def test_a_wrong_entry_makes_no_key(maker, clock, code, name, days):
    until = None if days is None else clock.today() + timedelta(days=days)
    with pytest.raises(KeyMakerError):
        maker.issue(code or new_code(), name, until)
    assert maker.keys == ()


def test_the_list_of_keys_survives_a_restart(maker, clock):
    first = maker.issue(new_code(), "Ännchen", clock.today())
    second = maker.issue(new_code(), "Ben")
    maker.revoke(second.key.code)
    again = KeyMaker(maker.folder, clock)
    assert again.keys == maker.keys and again.keys[0] == first
    assert again.keys[1].revoked == clock.today()


# ---------------------------------------------------------------- revoking

def test_revoking_reaches_the_app_with_the_list(maker, pc):
    app, other = pc(maker, "one"), pc(maker, "two")
    app.enter(maker.issue(app.check().code, "Anna").text)
    other.enter(maker.issue(other.check().code, "Ben").text)
    empty = maker.revocation_list()
    assert maker.revoke(app.check().code) == 1
    assert app.check().opens  # the documented limit: not before it has the list
    data = maker.revocation_list()
    for each in (app, other):
        each.install_list(data)
        with pytest.raises(OlderFileError):
            each.install_list(empty)
    assert app.check().state == State.REVOKED and other.check().opens
    assert app.enter(maker.issue(app.check().code, "Anna").text).opens  # allowed again


def test_the_list_of_revoked_keys_holds_no_names_or_codes(maker):
    issued = maker.issue(new_code(), "Anna")
    maker.revoke(issued.key.code)
    keys = parse_public_keys(maker.public_file())
    content = read_signed(maker.revocation_list(), REVOKED, keys=keys).content
    assert json.loads(content) == {"revoked": [issued.key.id]}


def test_every_new_list_has_a_higher_number_even_after_an_old_backup(maker, clock, tmp_path):
    keys = parse_public_keys(maker.public_file())

    def number(maker):
        return read_signed(maker.revocation_list(), REVOKED, keys=keys).number

    backup = maker.back_up(tmp_path)
    numbers = [number(maker), number(maker)]
    assert numbers[0] == numbers[1]  # the same list again
    for _ in range(3):  # within one minute
        maker.revoke(maker.issue(new_code(), "Anna").key.code)
        numbers.append(number(maker))
    assert numbers[1:] == sorted(set(numbers))
    clock.now += timedelta(days=1)
    restored = KeyMaker(tmp_path / "new pc", clock)
    restored.restore(backup)
    restored.unlock(PASSPHRASE)
    assert number(restored) > numbers[-1]


# ---------------------------------------------------------------- the private key

def test_the_private_key_is_only_stored_encrypted(maker, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    raw = maker._private.private_bytes_raw()
    issued = maker.issue(new_code(), "Anna")
    maker.revoke(issued.key.code)
    project = tmp_path / "project"
    project.mkdir()
    (project / "public_keys.json").write_text("{}")
    maker.write_into_app(project)
    (tmp_path / "list.json").write_bytes(maker.revocation_list())
    (tmp_path / "rules.json").write_bytes(maker.sign_file("rules", b"{}"))
    maker.back_up(tmp_path)
    maker.replace_pair(OTHER)
    stored = everything_in(tmp_path)
    for form in (raw, raw.hex().encode(), vault.to_text(raw).encode(),
                 PASSPHRASE.encode(), OTHER.encode()):
        assert form not in stored
    assert b"PRIVATE KEY" not in stored and caplog.text == ""


def test_nothing_is_signed_without_the_passphrase(maker, clock):
    locked = KeyMaker(maker.folder, clock)
    for action in (lambda: locked.issue(new_code(), "Anna"), locked.revocation_list,
                   lambda: locked.sign_file("rules", b"{}")):
        with pytest.raises(KeyMakerError, match="passphrase"):
            action()
    with pytest.raises(WrongPassphrase) as error:
        locked.unlock("wrong " + PASSPHRASE)
    assert "wrong " not in str(error.value) and not locked.unlocked
    locked.unlock(PASSPHRASE)
    assert locked.issue(new_code(), "Anna")


def test_a_short_passphrase_is_refused(tmp_path):
    maker = KeyMaker(tmp_path / "maker")
    with pytest.raises(KeyMakerError, match="12"):
        maker.create("too short")
    assert not maker.exists


def test_the_real_cost_of_guessing_works(monkeypatch):
    monkeypatch.undo()
    assert vault.COST >= 2**17
    private = vault.Ed25519PrivateKey.generate()
    opened = vault.unlock(vault.lock(private, PASSPHRASE), PASSPHRASE)
    assert opened.private_bytes_raw() == private.private_bytes_raw()


@pytest.mark.parametrize("content", [
    b"", b"[]", b"{}", b"\xff", b'{"kind": "something else"}'])
def test_damaged_files_are_named_and_nothing_is_overwritten(maker, clock, content):
    private, register = maker.folder / PRIVATE, maker.folder / REGISTER
    good = private.read_bytes()
    private.write_bytes(content)
    with pytest.raises(KeyMakerError, match="backup"):
        KeyMaker(maker.folder, clock).unlock(PASSPHRASE)
    private.write_bytes(good)
    register.write_bytes(content)
    with pytest.raises(KeyMakerError, match="backup"):
        KeyMaker(maker.folder, clock)
    register.unlink()
    with pytest.raises(KeyMakerError, match="missing"):
        KeyMaker(maker.folder, clock)
    assert private.read_bytes() == good


# ---------------------------------------------------------------- replacing the pair

def test_after_replacing_the_pair_old_keys_work_only_while_the_owner_lets_them(maker, pc, clock):
    app = pc(maker)
    old_key = maker.issue(app.check().code, "Anna").text
    revoked = maker.issue(new_code(), "Ben")
    maker.revoke(revoked.key.code)
    app.enter(old_key)
    before = maker.revocation_list()
    locked = KeyMaker(maker.folder, clock)  # the passphrase is lost, for example
    locked.replace_pair(OTHER)
    updated = pc(locked, old=True)
    assert updated.check().opens
    updated.install_list(before)
    updated.install_list(locked.revocation_list())  # newer, and knows the same revocations
    content = read_signed(locked.revocation_list(), REVOKED,
                          keys=parse_public_keys(locked.public_file())).content
    assert revoked.key.id.encode() in content
    assert pc(locked, old=False).check().state == State.CHANGED
    assert updated.enter(locked.issue(app.check().code, "Anna").text).opens
    assert pc(locked, old=False).check().opens
    assert len(list(maker.folder.glob("replaced *.key"))) == 1


def test_a_new_pair_never_deletes_a_list_whose_private_key_is_gone(maker, clock):
    maker.issue(new_code(), "Anna")
    register = (maker.folder / REGISTER).read_bytes()
    (maker.folder / PRIVATE).unlink()
    fresh = KeyMaker(maker.folder, clock)
    fresh.create(OTHER)
    assert fresh.keys == ()
    assert [path.read_bytes() for path in maker.folder.glob("replaced *.json")] == [register]


def test_a_second_pair_is_never_made_by_accident(maker, tmp_path):
    before = maker.public
    with pytest.raises(KeyMakerError):
        maker.create(OTHER)
    with pytest.raises(KeyMakerError):
        maker.restore(tmp_path)
    assert maker.public == before


# ---------------------------------------------------------------- backup

def test_a_backup_brings_everything_to_a_new_pc(maker, clock, tmp_path):
    issued = maker.issue(new_code(), "Anna")
    assert not maker.backed_up
    folder = maker.back_up(tmp_path / "stick")
    assert maker.backed_up and KeyMaker(maker.folder, clock).backed_up
    new = KeyMaker(tmp_path / "new pc", clock)
    new.restore(folder)
    assert new.keys == (issued,) and new.public == maker.public and new.backed_up
    new.unlock(PASSPHRASE)
    new.issue(new_code(), "Ben")
    assert not new.backed_up


def test_a_backup_never_goes_into_a_project(maker, tmp_path):
    (tmp_path / "project" / ".git").mkdir(parents=True)
    (tmp_path / "project" / "docs").mkdir()
    for place in ("project", "project/docs"):
        with pytest.raises(KeyMakerError, match="project"):
            maker.back_up(tmp_path / place)
    assert not maker.backed_up


def test_a_folder_without_a_backup_is_refused(tmp_path, clock):
    maker = KeyMaker(tmp_path / "maker", clock)
    with pytest.raises(KeyMakerError, match="no backup"):
        maker.restore(tmp_path)
    assert not maker.exists


def test_the_folder_is_apart_from_the_apps_data(monkeypatch):
    from draftiqe7.paths import data_dir
    monkeypatch.delenv("DRAFTIQE7_KEYMAKER_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(Path.cwd() / "local"))
    app = data_dir({"LOCALAPPDATA": str(Path.cwd() / "local")}, "win32")
    assert app.parent == default_folder().parent and app != default_folder()


# ---------------------------------------------------------------- into the app, and signing

def test_public_key_and_list_are_put_into_the_project(maker, tmp_path):
    folder = tmp_path / "src" / "draftiqe7" / "access"
    folder.mkdir(parents=True)
    with pytest.raises(KeyMakerError, match="project folder"):
        maker.write_into_app(tmp_path)
    (folder / "public_keys.json").write_text('{"format": 1, "keys": []}')
    assert maker.write_into_app(tmp_path) == folder
    keys = parse_public_keys((folder / "public_keys.json").read_bytes())
    assert len(keys) == 1
    assert (folder / "revoked_keys.json").read_bytes() == b"{}\n"
    maker.revoke(maker.issue(new_code(), "Anna").key.code)
    maker.write_into_app(tmp_path)
    assert read_signed((folder / "revoked_keys.json").read_bytes(), REVOKED, keys=keys)
    assert {path.name for path in folder.iterdir()} == {"public_keys.json", "revoked_keys.json"}


def test_a_file_is_signed_with_a_rising_number(maker):
    keys = parse_public_keys(maker.public_file())
    first = read_signed(maker.sign_file("rules", b"one"), "rules", keys=keys)
    second = read_signed(maker.sign_file("rules", b"two"), "rules",
                         newer_than=first.number, keys=keys)
    assert second.content == b"two"
    for wrong in (REVOKED, "", "Bad Name"):
        with pytest.raises(KeyMakerError):
            maker.sign_file(wrong, b"")


# ---------------------------------------------------------------- a new version of the app

PROGRAM = b"MZ sample installer " * 1000


@pytest.fixture
def built(tmp_path):
    path = tmp_path / "dist" / "DraftIqE7-Setup-0.9.2.exe"
    path.parent.mkdir()
    path.write_bytes(PROGRAM)
    (tmp_path / "shared").mkdir()
    return path


def offered(maker, folder, version="0.9.1", seen=0):
    return look(folder, parse_public_keys(maker.public_file()), version, seen, Event())


def test_a_prepared_update_is_offered_by_the_app(maker, built, tmp_path):
    notice = maker.prepare_update(built, "  Faster\tstart.\r\n\nNew heroes. ", tmp_path / "shared")
    found = offered(maker, tmp_path / "shared")
    assert found.notice == notice and notice.changes == "Faster start.\n\nNew heroes."
    assert offered(maker, tmp_path / "shared", "0.9.2").notice is None
    names = {path.name for path in (tmp_path / "shared").iterdir()}
    assert names == {built.name, "DraftIqE7-update.json"}
    # Again, from the folder itself: a higher number, and the installer stays whole.
    maker.prepare_update(tmp_path / "shared" / built.name, "Better words", tmp_path / "shared")
    again = offered(maker, tmp_path / "shared", seen=found.number + 1)
    assert again.notice.changes == "Better words" and again.number == found.number + 1


def test_a_wrong_choice_announces_nothing(maker, built, tmp_path):
    shared = tmp_path / "shared"
    other = built.with_name("setup.exe")
    other.write_bytes(PROGRAM)
    text = built.with_name("DraftIqE7-Setup-0.9.3.exe")
    text.write_bytes(b"not a program")
    empty = built.with_name("DraftIqE7-Setup-0.9.4.exe")
    empty.touch()
    for path, changes in ((other, "x"), (text, "x"), (empty, "x"), (built, " "),
                          (built, "x" * 2001)):
        with pytest.raises(KeyMakerError):
            maker.prepare_update(path, changes, shared)
    assert list(shared.iterdir()) == []
    with pytest.raises(KeyMakerError, match="Prepare an update"):
        maker.sign_file("app-update", b"{}")


def test_an_update_needs_the_passphrase(maker, built, tmp_path, clock):
    locked = KeyMaker(maker.folder, clock)
    with pytest.raises(KeyMakerError, match="passphrase"):
        locked.prepare_update(built, "x", tmp_path / "shared")
    assert list((tmp_path / "shared").iterdir()) == []
