"""Files the owner has signed, such as rules or knowledge (M13A)."""

import json

import pytest

from draftiqe7.access import public_keys
from draftiqe7.access.signed import OlderFileError, SignedFile, SignedFileError, read_signed
from draftiqe7.access.signed import signed_message
from test_access_keys import TODAY, Owner

CONTENT = '{"rules": "Sample ᴱ⁷"}\n'.encode()


@pytest.fixture
def owner():
    return Owner()


def test_a_signed_file_gives_back_its_exact_content(owner):
    file = read_signed(owner.file("rules", 7, CONTENT), "rules", newer_than=6, keys=owner.keys)
    assert file == SignedFile("rules", 7, TODAY, CONTENT)


def test_an_older_or_equal_number_is_refused(owner):
    data = owner.file("rules", 7, CONTENT)
    for in_use in (7, 8):
        with pytest.raises(OlderFileError):
            read_signed(data, "rules", newer_than=in_use, keys=owner.keys)


def test_a_file_for_another_channel_is_refused(owner):
    with pytest.raises(SignedFileError, match="something else"):
        read_signed(owner.file("rules", 1, CONTENT), "knowledge", keys=owner.keys)


@pytest.mark.parametrize("field, value", [
    ("channel", "knowledge"), ("number", 8), ("made", "2026-12-25"), ("content", "AAAA"),
    ("signature", "A" * 86), ("signature", ""), ("signature", "AAAA")])
def test_every_fact_is_covered_by_the_signature(owner, field, value):
    fields = json.loads(owner.file("rules", 7, CONTENT)) | {field: value}
    with pytest.raises(SignedFileError, match="changed"):
        read_signed(json.dumps(fields).encode(), fields["channel"], keys=owner.keys)


@pytest.mark.parametrize("change", [
    {"format": 2}, {"number": 0}, {"number": True}, {"number": "7"}, {"number": 10**12},
    {"channel": "Bad\nname"}, {"channel": None}, {"made": "never"}, {"made": 5},
    {"content": "?"}, {"content": None}, {"more": 1}])
def test_a_wrong_form_is_refused(owner, change):
    fields = json.loads(owner.file("rules", 7, CONTENT)) | change
    with pytest.raises(SignedFileError):
        read_signed(json.dumps(fields).encode(), "rules", keys=owner.keys)


@pytest.mark.parametrize("data", [b"", b"[]", b"1", b"{}", b"\xff", b"[" * 100_000])
def test_what_is_no_signed_file_is_refused(owner, data):
    with pytest.raises(SignedFileError):
        read_signed(data, "rules", keys=owner.keys)


def test_a_file_that_is_too_large_is_refused_before_it_is_read(owner, monkeypatch):
    monkeypatch.setattr("draftiqe7.access.signed.MAX_BYTES", 50)
    with pytest.raises(SignedFileError, match="too large"):
        read_signed(owner.file("rules", 1, CONTENT), "rules", keys=owner.keys)


def test_without_a_public_key_no_file_is_trusted(owner, tmp_path, monkeypatch):
    monkeypatch.setattr(public_keys, "FILE", tmp_path / "keys.json")
    data = owner.file("rules", 1, CONTENT)
    public_keys.FILE.write_text('{"format": 1, "keys": []}')
    with pytest.raises(SignedFileError, match="no public key"):
        read_signed(data, "rules")
    public_keys.FILE.write_text(json.dumps({"format": 1, "keys": [owner.public]}))
    assert read_signed(data, "rules").content == CONTENT


def test_a_signature_for_a_key_never_fits_a_file(owner):
    assert signed_message(SignedFile("rules", 1, TODAY, b"")).startswith(b"DRAFTIQE7 signed file")
