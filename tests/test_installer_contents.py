"""The check of a built program's contents (release criteria 15 and 19), with planted faults.

The built folder here is made of the app's own data files and an empty program file.
"""

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_package  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"invented"


@pytest.fixture
def built(tmp_path, monkeypatch):
    dist = tmp_path / "DraftIqE7"
    shutil.copytree(check_package.SOURCES, dist / "_internal" / "draftiqe7",
                    ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    (dist / "DraftIqE7.exe").write_bytes(b"MZ invented")
    monkeypatch.setattr(check_package, "modules",
                        lambda program: [("draftiqe7.ui", b""), ("json", b"")])
    return dist


def plant(dist, name, content=b"{}"):
    path = dist / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_a_clean_build_passes_and_is_listed(built, capsys, monkeypatch):
    plant(built, "_internal/PySide6/Qt6Core.dll", b"MZ KeyMaker inside a library")
    plant(built, "_internal/cryptography-1.0.dist-info/METADATA", b"Name: cryptography")
    faults, files = check_package.check(built)
    assert faults == []
    assert check_package.main([str(built)]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name, _ in files)
    assert "Largest parts" in out and "PASSED" in out


@pytest.mark.parametrize("name, content", [
    ("_internal/hero_data/heroes.json", b"{}"),
    ("_internal/heroes.json", b"{}"),
    ("_internal/draftiqe7/heroes.previous.json", b"{}"),
    ("_internal/portraits/c0001.png", PNG),
    ("_internal/draftiqe7/assets/c0001.webp", b"RIFF0000WEBP"),
    ("_internal/picture.bin", PNG),  # a picture under another name
    ("_internal/rta_season.json", b"{}"),
    ("_internal/anything.json", b"{}"),
    ("_internal/household-pack.zip", b"PK"),
    ("_internal/user.db", b""),
    ("_internal/innocent.bin", b"SQLite format 3\x00"),
    ("_internal/app.log", b""),
    ("_internal/crash.txt", b""),
    ("_internal/keymaker/maker.pyc", b""),
    ("_internal/draftiqe7_keymaker.pyd", b""),
    ("_internal/signing.key", b""),
    ("_internal/notes.bin", b"-----BEGIN " + b"PRIVATE KEY-----\nAAAAAAAAAAAAAAAAAAAA"),
    ("_internal/saved.bin", b'{"kind": "draftiqe7-private-key"}'),
    ("_internal/.env", b""),
    ("_internal/settings.cfg", b"token=ghp_" + b"a" * 36),
    ("_internal/sample_heroes.json", b"{}"),
    ("_internal/data.bin", b'{"id": "sample:1"}'),
    ("_internal/test_coach.pyc", b""),
    ("_internal/tests/helper.pyc", b""),
])
def test_each_planted_fault_is_found(built, name, content):
    plant(built, name, content)
    faults, _ = check_package.check(built)
    assert any(name in fault for fault in faults), faults
    assert check_package.main([str(built)]) == 1


def test_a_changed_or_missing_file_of_ours_is_found(built):
    plant(built, "_internal/draftiqe7/assets/icon.png", PNG)
    (built / "_internal/draftiqe7/db/schema.sql").unlink()
    faults = " | ".join(check_package.check(built)[0])
    assert "assets/icon.png: not one of the app's own files" in faults
    assert "db/schema.sql: missing" in faults


@pytest.mark.parametrize("name, code", [
    ("test_coach", b""), ("tests.hero_datasets", b""), ("pytest", b""),
    ("draftiqe7_keymaker.maker", b""), ("draftiqe7.tests", b""),
    ("draftiqe7.x", b"Ed25519PrivateKey"), ("draftiqe7.x", b'"sample:7"'),
    ("__main__", b"import keymaker"),
])
def test_modules_inside_the_program_are_judged(built, monkeypatch, name, code):
    monkeypatch.setattr(check_package, "modules",
                        lambda program: [("draftiqe7.ui", b""), (name, code)])
    faults, _ = check_package.check(built)
    assert any(name in fault for fault in faults)


def test_what_cannot_be_looked_into_does_not_pass(built, monkeypatch):
    monkeypatch.setattr(check_package, "modules", lambda program: [])
    assert "not found" in " ".join(check_package.check(built)[0])
    monkeypatch.undo()
    assert "could not be read" in " ".join(check_package.check(built)[0])
    (built / "DraftIqE7.exe").unlink()
    assert "No program file" in " ".join(check_package.check(built)[0])


def test_the_owner_is_told_when_no_access_key_is_set_up(tmp_path):
    keys = tmp_path / "access" / "public_keys.json"
    keys.parent.mkdir()
    keys.write_text('{"format": 1, "keys": []}', encoding="ascii")
    assert "criterion 19" in check_package.notes(tmp_path)[0]
    keys.write_text('{"format": 1, "keys": ["invented"]}', encoding="ascii")
    assert check_package.notes(tmp_path) == []
