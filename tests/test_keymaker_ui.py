"""The key maker's window (M13A)."""

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "keymaker"))

from draftiqe7.access.checking import Access, State  # noqa: E402
from draftiqe7.access.public_keys import parse_public_keys  # noqa: E402
from draftiqe7_keymaker import vault  # noqa: E402
from draftiqe7_keymaker.maker import KeyMaker  # noqa: E402
from draftiqe7_keymaker.window import KeyMakerWindow  # noqa: E402

PASSPHRASE = "sample words for tests only"


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(vault, "COST", 2**4)


@pytest.fixture
def said(monkeypatch):
    """Every message, answered with yes."""
    messages = []

    def note(answer):
        return staticmethod(lambda _parent, _title, text, *_: messages.append(text) or answer)

    monkeypatch.setattr(QMessageBox, "warning", note(None))
    monkeypatch.setattr(QMessageBox, "information", note(None))
    monkeypatch.setattr(QMessageBox, "question", note(QMessageBox.StandardButton.Yes))
    return messages


@pytest.fixture
def window(tmp_path, said):
    window = KeyMakerWindow(KeyMaker(tmp_path / "maker"))
    window.show()
    yield window
    window.close()
    window.deleteLater()


def create(window):
    window.new_pass.setText(PASSPHRASE)
    window.new_again.setText(PASSPHRASE)
    window.create_pair()


def choose_file(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *_: (str(path), "")))


def test_from_nothing_to_a_working_and_a_revoked_key(window, tmp_path, said, monkeypatch):
    assert window.pages.currentWidget() is window.first
    create(window)
    assert window.pages.currentWidget() is window.work
    assert "backup" in window.notice.text() and window.notice.isVisible()

    app = Access(tmp_path / "pc", public_keys=parse_public_keys(window._maker.public_file()))
    window.code.setText(app.check().code)
    window.name.setText("Anna")
    window.make_key()
    choose_file(monkeypatch, tmp_path / "key.txt")
    window._ask_save_key()
    assert app.enter((tmp_path / "key.txt").read_text()).opens

    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *_: str(tmp_path / "stick")))
    window._ask_backup()
    assert not window.notice.isVisible()

    window.table.selectRow(0)
    window._ask_revoke()
    assert window.table.item(0, 4).text().startswith("Revoked")
    assert window.notice.isVisible()  # the revocation is not in the backup
    window.table.selectRow(0)
    assert not window.revoke_button.isEnabled()
    choose_file(monkeypatch, tmp_path / "list.json")
    window._ask_save_list()
    app.install_list((tmp_path / "list.json").read_bytes())
    assert app.check().state == State.REVOKED
    assert not any(PASSPHRASE in text for text in said)


def test_mistakes_are_explained_and_change_nothing(window, said):
    window.new_pass.setText(PASSPHRASE)
    window.new_again.setText(PASSPHRASE + "x")
    window.create_pair()
    assert "not the same" in said[-1] and window.pages.currentWidget() is window.first
    create(window)
    window.code.setText("ABCD")
    window.name.setText("Anna")
    window.make_key()
    assert "installation code" in said[-1] and not window.copy.isEnabled()


def test_a_second_start_asks_for_the_passphrase(window, tmp_path, said):
    create(window)
    window.code.setText("")
    again = KeyMakerWindow(KeyMaker(tmp_path / "maker"))
    assert again.pages.currentWidget() is again.lock_page
    again.passphrase.setText("wrong words")
    again.unlock()
    assert "not right" in said[-1] and again.passphrase.text() == ""
    again.passphrase.setText(PASSPHRASE)
    QTest.keyClick(again.passphrase, Qt.Key.Key_Return)
    assert again.pages.currentWidget() is again.work


def test_a_lost_passphrase_leads_to_a_new_pair(window, tmp_path, monkeypatch):
    create(window)
    old = window._maker.public
    again = KeyMakerWindow(KeyMaker(tmp_path / "maker"))
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *_: ("another sample phrase", True)))
    again._ask_replace()
    assert again.pages.currentWidget() is again.work
    assert again._maker.public != old and not again.keep_old.isHidden()


def test_the_table_shows_the_newest_first_and_a_key_again(window):
    from draftiqe7.access.keys import new_code
    create(window)
    for name in ("First", "Second"):
        window.code.setText(new_code())
        window.name.setText(name)
        window.make_key()
    assert [window.table.item(row, 0).text() for row in range(2)] == ["Second", "First"]
    window.table.selectRow(1)
    window.again.click()
    assert window.result.toPlainText() == window._maker.keys[0].text


def test_the_end_date_reaches_the_key(window):
    from draftiqe7.access.keys import new_code
    create(window)
    window.ends.setChecked(True)
    window.until.setDate(QDate(2090, 1, 2))
    window.code.setText(new_code())
    window.name.setText("Anna")
    window.make_key()
    assert window._maker.keys[0].key.until.isoformat() == "2090-01-02"


def test_controls_are_named_and_secrets_hidden(window):
    for field in (window.new_pass, window.new_again, window.passphrase):
        assert field.echoMode() == QLineEdit.EchoMode.Password and field.accessibleName()
    for field in (window.code, window.name, window.until, window.result, window.table):
        assert field.accessibleName()
    for button in window.findChildren(QAbstractButton):
        if button.parent() and button.metaObject().className() == "Button":
            assert button.text() and button.focusPolicy() & Qt.FocusPolicy.TabFocus


def test_it_fits_a_small_screen(window):
    create(window)
    QApplication.processEvents()
    size = window.minimumSizeHint()
    assert size.width() <= 1000 and size.height() <= 640


def test_an_update_is_prepared_in_three_steps(window, tmp_path, said, monkeypatch):
    create(window)
    installer = tmp_path / "DraftIqE7-Setup-0.9.2.exe"
    installer.write_bytes(b"MZ sample")
    (tmp_path / "shared").mkdir()
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *_: (str(installer), "")))
    monkeypatch.setattr(QInputDialog, "getMultiLineText", staticmethod(lambda *_: ("New", True)))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *_: str(tmp_path / "shared")))
    [button] = [b for b in window.findChildren(QAbstractButton) if b.text() == "Prepare an update…"]
    button.click()
    assert "Both files" in said[-1]
    assert {path.name for path in (tmp_path / "shared").iterdir()} == {
        installer.name, "DraftIqE7-update.json"}
