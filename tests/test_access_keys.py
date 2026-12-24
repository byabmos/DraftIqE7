"""The access check of the app (M13A). Every private key here is made for one test only."""

import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from draftiqe7.access import checking, public_keys
from draftiqe7.access.checking import FOLDER, REVOKED, Access, State, list_content
from draftiqe7.access.keys import (
    AccessKey,
    NotSigned,
    UnreadableKey,
    key_facts,
    key_message,
    key_text,
    new_code,
    read_code,
    read_key,
)
from draftiqe7.access.public_keys import PublicKeysError, parse_public_keys, to_text
from draftiqe7.access.signed import (
    OlderFileError,
    SignedFile,
    SignedFileError,
    envelope,
    read_signed,
    signed_message,
)

TODAY = date(2026, 12, 24)
ID = "0123456789ab"


class Owner:
    """Signs as the key maker does, without needing it."""

    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        self.keys = (self.private.public_key(),)
        self.public = to_text(self.keys[0].public_bytes_raw())

    def key(self, code, until=None, id=ID, name="Anna", made=TODAY):
        return self.seal(key_facts(AccessKey(id, name, code, made, until)))

    def seal(self, facts):
        return key_text(facts, self.private.sign(key_message(facts)))

    def file(self, channel=REVOKED, number=1, content=None):
        file = SignedFile(channel, number, TODAY,
                          list_content([ID]) if content is None else content)
        return envelope(file, self.private.sign(signed_message(file)))


class Clock:
    def __init__(self, today=TODAY):
        self.today = today

    def __call__(self):
        return self.today


@pytest.fixture
def owner():
    return Owner()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def access(tmp_path, owner, clock):
    return Access(tmp_path, public_keys=owner.keys, today=clock)


def code_of(access):
    return access.check().code


# ---------------------------------------------------------------- installation codes

def test_a_code_is_random_and_read_however_it_is_typed():
    codes = {new_code() for _ in range(200)}
    assert len(codes) == 200
    for code in codes:
        assert read_code(code) == code
        assert read_code(f"  {code.lower().replace('-', ' ')}\n") == code
        assert read_code(code.replace("1", "l").replace("0", "o")) == code


def test_every_single_typing_mistake_in_a_code_is_noticed_almost_always():
    code = new_code()
    accepted = 0
    for place, letter in enumerate(code):
        for other in "0123456789ABCDEFGHJKMNPQRSTVWXYZ":
            if letter not in ("-", other):
                try:
                    read_code(code[:place] + other + code[place + 1:])
                    accepted += 1
                except ValueError:
                    pass
    assert accepted <= 1  # one in a million by chance


@pytest.mark.parametrize("text", [
    "", "ABCD", "x" * 5000, "ÄÖÜß-" * 5, "0000-0000-0000-0000-0000"])
def test_what_is_no_code_is_refused(text):
    with pytest.raises(ValueError):
        read_code(text)


# ---------------------------------------------------------------- a key and this installation

def test_a_key_for_this_installation_opens_the_app_and_is_kept(tmp_path, access, owner, clock):
    first = access.check()
    assert first.state == State.MISSING and not first.opens
    status = access.enter(owner.key(first.code))
    assert status.opens and status.state == State.VALID and "Anna" in status.message
    again = Access(tmp_path, public_keys=owner.keys, today=clock).check()
    assert again.opens and again.code == first.code  # asked only once


def test_a_key_survives_what_a_mail_program_does_to_it(access, owner):
    key = owner.key(code_of(access))
    folded = "\r\n ".join(key[i:i + 40] for i in range(0, len(key), 40))
    assert access.enter(f"\n {folded} \n").opens


def test_a_key_for_another_installation_is_refused(tmp_path, access, owner, clock):
    other = Access(tmp_path / "other", public_keys=owner.keys, today=clock)
    key = owner.key(code_of(other))
    assert other.enter(key).opens
    status = access.enter(key)
    assert status.state == State.WRONG_PC and not status.opens
    assert "another installation" in status.message
    assert access.check().state == State.MISSING  # and it was not kept


def test_any_single_changed_character_is_refused(access, owner):
    key = owner.key(code_of(access), TODAY + timedelta(days=30))
    for place, letter in enumerate(key):
        changed = key[:place] + ("A" if letter != "A" else "B") + key[place + 1:]
        assert access.enter(changed).state in (State.CHANGED, State.DAMAGED), place
        # One that stays readable is called changed, wherever it is.
    inside = key.index(".") + 10
    changed = key[:inside] + ("A" if key[inside] != "A" else "B") + key[inside + 1:]
    status = access.enter(changed)
    assert status.state == State.CHANGED and "changed" in status.message


def test_changed_facts_with_the_old_signature_are_refused(access, owner):
    code = code_of(access)
    signature = owner.key(code, TODAY).split(".")[2]
    longer = key_facts(AccessKey(ID, "Anna", code, TODAY, None))
    assert access.enter(f"DE7K1.{to_text(longer)}.{signature}").state == State.CHANGED


@pytest.mark.parametrize("text", [
    "", "hello", "DE7K1", "DE7K1..", "DE7K1.abc", "DE7K1.a.b", "DE7K2.abcd.abcd", "x" * 100_000,
    "DE7K1.ä.ö", "\x00", "DE7K1." + "A" * 3000 + ".AAAA"])
def test_what_is_no_key_is_called_damaged(access, text):
    assert access.enter(text).state == State.DAMAGED


def test_a_cut_off_key_is_refused(access, owner):
    key = owner.key(code_of(access))
    for length in range(len(key)):
        assert access.enter(key[:length]).state in (State.DAMAGED, State.CHANGED)


def test_a_key_of_somebody_else_is_refused(access):
    assert access.enter(Owner().key(code_of(access))).state == State.CHANGED


@pytest.mark.parametrize("facts", [
    b"[]", b"1", b"nonsense", b"{}", b"\xff", b"[" * 900,
    b'{"id":"x","name":"A","code":"","made":"2026-01-01","until":null}',
    b'{"id":"0123456789ab","name":1,"code":"","made":"2026-01-01","until":null}'])
def test_signed_facts_this_version_does_not_know_are_refused(owner, facts):
    with pytest.raises(UnreadableKey):
        read_key(owner.seal(facts), owner.keys)


def test_a_signature_for_another_purpose_never_makes_a_key(owner):
    facts = key_facts(AccessKey(ID, "Anna", new_code(), TODAY))
    with pytest.raises(NotSigned):
        read_key(key_text(facts, owner.private.sign(facts)), owner.keys)


def test_a_wrong_key_does_not_replace_a_working_one(access, owner):
    code = code_of(access)
    access.enter(owner.key(code))
    for wrong in ("hello", owner.key(new_code()), owner.key(code, TODAY - timedelta(days=1))):
        assert not access.enter(wrong).opens
        assert access.check().opens


# ---------------------------------------------------------------- end date and the clock

def test_the_last_day_still_works_and_the_next_does_not(access, owner, clock):
    until = TODAY + timedelta(days=10)
    assert "3 January 2027" in access.enter(owner.key(code_of(access), until)).message
    clock.today = until
    assert access.check().opens
    clock.today = until + timedelta(days=1)
    status = access.check()
    assert status.state == State.EXPIRED and "ended on 3 January 2027" in status.message
    assert access.enter(owner.key(status.code, until)).state == State.EXPIRED


def test_a_clock_set_back_does_not_revive_an_ended_key(access, owner, clock):
    access.enter(owner.key(code_of(access), TODAY + timedelta(days=10)))
    clock.today = TODAY + timedelta(days=11)
    assert access.check().state == State.EXPIRED
    clock.today = TODAY
    status = access.check()
    assert status.state == State.EXPIRED and "only a new key helps" in status.message
    # Entering the same key again does not help. A new one from the owner does.
    assert access.enter(owner.key(status.code, TODAY + timedelta(days=10))).state == State.EXPIRED
    assert access.enter(owner.key(status.code, TODAY + timedelta(days=9), id="a" * 12)).opens


def test_a_clock_that_is_a_little_or_very_wrong_locks_nobody_out(access, owner, clock):
    clock.today = date(2000, 1, 1)  # an empty battery on the main board
    assert access.enter(owner.key(code_of(access), TODAY + timedelta(days=10))).opens
    assert access.check().opens
    endless = owner.key(code_of(access), id="b" * 12)
    clock.today = date(2090, 1, 1)
    assert access.enter(endless).opens
    clock.today = TODAY
    assert access.check().opens


def test_a_clock_set_forward_ends_the_key_and_the_way_out_is_told(access, owner, clock):
    until = TODAY + timedelta(days=10)
    access.enter(owner.key(code_of(access), until))
    clock.today = date(2090, 1, 1)
    status = access.check()
    assert status.state == State.EXPIRED and "it is 1 January 2090" in status.message
    new = owner.key(status.code, until, id="f" * 12)
    assert "clock right first" in access.enter(new).message
    clock.today = TODAY
    assert "only a new key helps" in access.check().message
    assert access.enter(new).opens  # having been refused before did not spoil it


# ---------------------------------------------------------------- revoking

def test_a_revoked_key_stops_once_the_list_is_there(access, owner):
    code = code_of(access)
    access.enter(owner.key(code))
    assert access.install_list(owner.file()).number == 1
    status = access.check()
    assert status.state == State.REVOKED and "revoked" in status.message
    assert access.enter(owner.key(code)).state == State.REVOKED
    assert access.enter(owner.key(code, id="c" * 12)).opens  # a new key for the same PC


def test_an_older_list_never_replaces_a_newer_one(access, owner):
    newer, older = owner.file(number=5), owner.file(number=4, content=list_content([]))
    access.install_list(newer)
    with pytest.raises(OlderFileError):
        access.install_list(older)
    access.install_list(newer)  # the same again is fine
    assert access.enter(owner.key(code_of(access))).state == State.REVOKED


def test_the_newer_of_the_shipped_and_the_received_list_counts(tmp_path, owner, clock):
    shipped = tmp_path / "shipped.json"
    access = Access(tmp_path, public_keys=owner.keys, shipped_list=shipped, today=clock)
    key = owner.key(code_of(access))
    access.install_list(owner.file(number=2, content=list_content([])))
    assert access.enter(key).opens
    shipped.write_bytes(owner.file(number=3))  # an update of the app
    assert access.check().state == State.REVOKED
    with pytest.raises(OlderFileError):
        access.install_list(owner.file(number=2, content=list_content([])))
    shipped.write_bytes(owner.file(number=1))  # an older version installed over it
    access.install_list(owner.file(number=3))
    assert access.check().state == State.REVOKED


@pytest.mark.parametrize("make", [
    lambda owner: b"", lambda owner: b"{}", lambda owner: b"[1]",
    lambda owner: Owner().file(), lambda owner: owner.file("rules"),
    lambda owner: owner.file(content=b"{}"), lambda owner: owner.file(content=b'{"revoked":[1]}'),
    lambda owner: owner.file(content=b"\xff"), lambda owner: owner.file() + b" " * 1_000_001])
def test_a_wrong_list_changes_nothing(access, owner, make):
    access.enter(owner.key(code_of(access)))
    with pytest.raises(SignedFileError):
        access.install_list(make(owner))
    assert access.check().opens


def test_a_damaged_kept_list_is_ignored_and_can_be_replaced(tmp_path, access, owner):
    access.enter(owner.key(code_of(access)))
    (tmp_path / FOLDER / "revoked.json").write_bytes(b"half a li")
    status = access.check()
    assert status.opens and "newest list" in status.warning
    access.install_list(owner.file())
    status = access.check()
    assert status.state == State.REVOKED and not status.warning
    assert (tmp_path / FOLDER / "revoked.damaged.json").read_bytes() == b"half a li"


def test_a_damaged_list_is_mentioned_until_a_good_one_is_there(tmp_path, owner, clock):
    shipped, kept = tmp_path / "shipped.json", tmp_path / FOLDER / "revoked.json"
    access = Access(tmp_path, public_keys=owner.keys, shipped_list=shipped, today=clock)
    code_of(access)
    shipped.write_bytes(owner.file(number=5))
    kept.write_bytes(b"broken")
    assert "damaged" in access.check().warning  # it may have been newer
    access.install_list(shipped.read_bytes())  # the same as the shipped one repairs it
    assert not access.check().warning
    # A list of a replaced key pair is no fault once there is a newer one.
    kept.write_bytes(Owner().file(number=4))
    assert not access.check().warning
    kept.write_bytes(Owner().file(number=6))
    assert "damaged" in access.check().warning
    kept.unlink()
    shipped.write_bytes(b"broken")
    assert "Install the app again" in access.check().warning


# ---------------------------------------------------------------- the files on this PC

def test_damaged_files_are_reported_and_a_key_can_be_entered_again(tmp_path, access, owner):
    key = owner.key(code_of(access))
    access.enter(key)
    for content in (b"", b"{}", b"\xff\xfe", b'{"key":1,"seen":null}', b'{"key":"x","seen":"y"}',
                    b"[" * 20_000):
        (tmp_path / FOLDER / "key.json").write_bytes(content)
        assert access.check().state == State.DAMAGED, content[:20]
    assert access.enter(key).opens


@pytest.mark.parametrize("damage", [None, b"", b"\xff", b"ABCD"])
def test_a_lost_code_comes_back_from_the_kept_key(tmp_path, access, owner, clock, damage):
    """Also from an ended key, so that the reason given stays the true one."""
    code, file = code_of(access), tmp_path / FOLDER / "installation.txt"

    def lose():
        file.unlink() if damage is None else file.write_bytes(damage)

    access.enter(owner.key(code, TODAY))
    lose()
    status = access.check()
    assert status.opens and status.code == code == file.read_text()
    clock.today += timedelta(days=1)
    lose()
    status = access.check()
    assert status.state == State.EXPIRED and status.code == code


@pytest.mark.parametrize("damage", [None, b"ABCD"])
def test_without_a_signed_key_a_lost_code_is_new_and_the_reason_true(
        tmp_path, access, owner, damage):
    old, folder = code_of(access), tmp_path / FOLDER
    old_key = owner.key(old)
    access.enter(old_key)
    # A key somebody else signed must not decide the code of this PC.
    (folder / "key.json").write_text(json.dumps({"key": Owner().key(old), "seen": None}))
    (folder / "installation.txt").unlink()
    if damage:
        (folder / "installation.txt").write_bytes(damage)
    status = access.check()
    assert status.code != old
    assert (folder / "installation.damaged.txt").read_bytes() == (damage or b"")
    status = access.enter(old_key)
    assert status.state == State.WRONG_PC and "lost or damaged" in status.message
    assert access.enter(owner.key(status.code)).opens
    assert "damaged" not in access.check().message


def test_a_first_start_does_not_speak_of_a_lost_code(tmp_path, access):
    assert "damaged" not in access.check().message
    assert [path.name for path in (tmp_path / FOLDER).iterdir()] == ["installation.txt"]


def test_an_entered_key_never_decides_the_code(tmp_path, access, owner):
    """Otherwise a copied key would fit any PC that has no code yet."""
    assert access.enter(owner.key(new_code())).state == State.WRONG_PC


def test_a_folder_that_cannot_be_used_is_explained(tmp_path, owner):
    (tmp_path / FOLDER).write_text("a file where the folder should be")
    access = Access(tmp_path, public_keys=owner.keys)
    status = access.check()
    assert status.state == State.UNREADABLE and "disk" in status.message
    with pytest.raises(SignedFileError):
        access.install_list(owner.file())


def test_a_failed_write_keeps_what_was_there(tmp_path, access, owner, monkeypatch):
    access.enter(owner.key(code_of(access)))
    kept = (tmp_path / FOLDER / "key.json").read_bytes()

    def fail(*_):
        raise OSError(28, "No space left")

    monkeypatch.setattr(checking.os, "replace", fail)
    assert access.enter(owner.key(code_of(access), id="d" * 12)).state == State.UNREADABLE
    with pytest.raises(SignedFileError, match="No space"):
        access.install_list(owner.file())
    assert (tmp_path / FOLDER / "key.json").read_bytes() == kept
    assert not list((tmp_path / FOLDER).glob("*.part"))


def test_only_its_own_folder_is_written(tmp_path, access, owner):
    (tmp_path / "user.db").write_bytes(b"profiles")
    access.enter("wrong")
    access.enter(owner.key(code_of(access), TODAY))
    access.install_list(owner.file())
    access.check()
    assert (tmp_path / "user.db").read_bytes() == b"profiles"
    assert {path.name for path in tmp_path.iterdir()} == {"user.db", FOLDER}


def test_neither_key_code_nor_name_is_logged(access, owner, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    code = code_of(access)
    key = owner.key(code, TODAY)
    access.enter(key)
    access.enter(owner.key(new_code()))
    (tmp_path / FOLDER / "installation.txt").write_text("broken")
    access.check()
    (tmp_path / FOLDER / "key.json").write_text("broken")
    (tmp_path / FOLDER / "installation.txt").write_text("broken")
    access.check()
    assert "restored from the key" in caplog.text and "so it is new" in caplog.text
    for private in (code, key, "Anna", ID):
        assert private not in caplog.text


# ---------------------------------------------------------------- the public keys

def test_without_a_public_key_the_app_opens_and_writes_nothing(tmp_path):
    access = Access(tmp_path, public_keys=())
    status = access.check()
    assert status.opens and status.state == State.NOT_SET_UP and "not set up" in status.message
    assert access.enter("anything").opens
    assert not list(tmp_path.iterdir())
    with pytest.raises(SignedFileError, match="no public key"):
        access.install_list(Owner().file())


def test_two_public_keys_work_side_by_side_and_the_old_one_can_be_dropped(tmp_path, clock):
    old, new = Owner(), Owner()
    both = Access(tmp_path, public_keys=new.keys + old.keys, today=clock)
    old_key = old.key(code_of(both))
    assert both.enter(old_key).opens
    only_new = Access(tmp_path, public_keys=new.keys, today=clock)
    assert only_new.check().state == State.CHANGED
    assert only_new.enter(new.key(code_of(both))).opens
    # A list signed with the dropped key no longer counts, whatever its number.
    both.install_list(old.file(number=999))
    assert only_new.check().opens
    only_new.install_list(new.file(number=1))
    assert only_new.check().state == State.REVOKED


def test_the_file_with_public_keys_is_read_strictly(owner):
    def file(*keys, **changes):
        return json.dumps({"format": 1, "keys": list(keys)} | changes).encode()

    second, third = Owner().public, Owner().public
    assert parse_public_keys(file()) == ()
    assert len(parse_public_keys(file(owner.public, second))) == 2
    for wrong in (b"", b"[]", b"{}", file(format=2), file(owner.public, second, third),
                  file(owner.public, owner.public), file("abc"), file(1), file(keys="abc")):
        with pytest.raises(PublicKeysError):
            parse_public_keys(wrong)


def test_a_damaged_or_missing_public_key_file_opens_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(public_keys, "FILE", tmp_path / "public_keys.json")
    access = Access(tmp_path)
    for content in (None, b"broken"):
        if content:
            public_keys.FILE.write_bytes(content)
        status = access.check()
        assert status.state == State.BAD_PROGRAM and not status.opens
        with pytest.raises(SignedFileError):
            access.install_list(b"{}")


LIBRARY = "cryptography.hazmat.primitives.asymmetric.ed25519"


def test_without_the_library_the_app_opens_or_says_so(tmp_path, owner, monkeypatch):
    monkeypatch.setattr(public_keys, "FILE", tmp_path / "public_keys.json")
    monkeypatch.setitem(sys.modules, LIBRARY, None)  # importing it fails now
    public_keys.FILE.write_text('{"format": 1, "keys": []}')
    assert Access(tmp_path).check().state == State.NOT_SET_UP
    public_keys.FILE.write_text(json.dumps({"format": 1, "keys": [owner.public]}))
    status = Access(tmp_path).check()
    assert status.state == State.NO_LIBRARY and "cannot be loaded" in status.message
    for refused in (lambda: Access(tmp_path).install_list(b"{}"), lambda: read_signed(b"", "x")):
        with pytest.raises(SignedFileError, match="cannot be loaded"):
            refused()


def test_the_shipped_files_are_usable():
    """Not that they are empty: the owner fills them in and then runs these tests."""
    # Not public_keys.FILE, which the other tests replace by an empty one.
    path = Path(public_keys.__file__).with_name("public_keys.json")
    keys = public_keys.load_public_keys(path)
    shipped = checking.SHIPPED_LIST.read_bytes()
    if shipped.strip() != b"{}":
        assert checking.read_signed(shipped, REVOKED, keys=keys)
