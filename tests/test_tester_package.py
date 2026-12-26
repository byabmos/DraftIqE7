"""The ZIP for the testers: only three files, checked, and texts that fit the app."""

import marshal
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

import account_files
from draftiqe7 import __version__
from draftiqe7.edition import MARKER, is_marker
from draftiqe7.ui.report_dialog import HAND_ON

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_package  # noqa: E402
import make_tester  # noqa: E402

TEXTS = ROOT / "installer" / "tester"
README = (TEXTS / make_tester.README).read_text(encoding="utf-8")


@pytest.fixture
def given(tmp_path):
    installer = tmp_path / f"DraftIqE7-Setup-{__version__}.exe"
    installer.write_bytes(b"MZ" + b"\0" * make_tester.LEAST_INSTALLER)
    texts = tmp_path / "texts"
    shutil.copytree(TEXTS, texts)
    return installer, texts, tmp_path / "out"


def test_the_zip_holds_three_files_and_nothing_else(given):
    (given[1] / "user.db").write_bytes(b"SQLite format 3\0")  # lies there, but is not taken
    path = make_tester.make(*given)
    assert path.name == f"DraftIqE7-Tester-{__version__}.zip"
    with zipfile.ZipFile(path) as archive:
        assert archive.namelist() == ["READ ME FIRST.txt", given[0].name, MARKER]
    assert [one.name for one in given[2].iterdir()] == [path.name]


@pytest.mark.parametrize("name, content", [
    (MARKER, b""), (MARKER, b"something else"),
    (make_tester.README, b"SQLite format 3\0 data"), (make_tester.README, b"a\0b"),
    (make_tester.README, b"token ghp_" + b"a" * 36), (make_tester.README, b"\x89PNG\r\n\x1a\n"),
    (make_tester.README, b"-----BEGIN " + b"PRIVATE KEY-----\nabcdefghijklmnopqrst"),
    (make_tester.README, b"x" * 30_000),
])
def test_secrets_user_data_and_damaged_texts_are_refused(given, name, content):
    (given[1] / name).write_bytes(content)
    with pytest.raises(make_tester.Refused):
        make_tester.make(*given)
    assert not given[2].exists() or not list(given[2].iterdir())


def test_nobodys_account_gets_into_the_package(given, tmp_path):
    """The owner's own Fribbels file, whatever it is called and wherever it lies."""
    content = account_files.write(tmp_path, account_files.account()).read_bytes()
    for name in ("autosave.json", "_internal/draftiqe7/data.bin", "notes", "a.pyc"):
        found = check_package.judge(name, content, {})
        assert any("own heroes and gear" in one for one in found), name
    inside = marshal.dumps(compile(f"KEPT = {content.decode()!r}", "x", "exec"))
    assert check_package.judge_module("draftiqe7.kept", inside)
    (given[1] / make_tester.README).write_bytes(b"Read me\r\n" + content[:15_000])
    with pytest.raises(make_tester.Refused, match="own heroes and gear"):
        make_tester.make(*given)


def test_the_app_itself_holds_nobodys_account():
    for path in sorted((ROOT / "src").rglob("*")):
        if path.is_file() and path.suffix != ".pyc":
            found = check_package.ACCOUNT.search(path.read_bytes())
            assert found is None, path
    # The tour lends heroes by how often others pick them, never from a list in the app.
    assert "autosave" not in (ROOT / "src/draftiqe7/ui/tour_steps.py").read_text("utf-8")


def test_a_missing_old_or_cut_installer_is_refused(given):
    installer, texts, target = given
    old = installer.with_name("DraftIqE7-Setup-0.1.0.exe")
    installer.rename(old)
    for wrong in (installer, old):
        with pytest.raises(make_tester.Refused, match="no installer of version"):
            make_tester.make(wrong, texts, target)
    installer.write_bytes(b"MZ short")
    with pytest.raises(make_tester.Refused, match="not a finished installer"):
        make_tester.make(installer, texts, target)


def test_the_batch_file_checks_the_program_first():
    script = (ROOT / "build_tester.bat").read_text(encoding="utf-8")
    assert script.index("tools\\check_package.py dist\\DraftIqE7") < script.index("make_tester.py")
    assert script.count("goto :failed") == 2


def test_the_texts_say_what_the_app_says():
    assert is_marker(TEXTS / MARKER)
    raw = (TEXTS / make_tester.README).read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n") and raw.isascii()  # for every Notepad
    assert max(map(len, README.splitlines())) <= 80
    for words in ("Extract All", "Windows protected your PC", "unknown publisher", "More info",
                  "Run anyway", MARKER, "Report or ask", "Next: read it", "Take this out",
                  "Save the file", "Show the file", "Uninstall", "Send my drafts and answers",
                  "Questions for you", "Choose the small file", "The app itself sends nothing"):
        assert words in " ".join(README.split()), words
    assert HAND_ON.removeprefix("Send this file to ").rstrip(".") in README


def test_nothing_here_can_send_anything():
    for path in [*(ROOT / "src" / "draftiqe7" / "tester").glob("*.py"),
                 *(ROOT / "src" / "draftiqe7" / "report").glob("*.py"),
                 *(ROOT / "src" / "draftiqe7" / "ui").glob("report_*.py")]:
        text = path.read_text(encoding="utf-8")
        assert not [word for word in ("urllib", "http", "socket", "ssl", "QtNetwork")
                    if f"import {word}" in text or f"from {word}" in text], path
