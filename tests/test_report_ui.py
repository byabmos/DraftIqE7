"""Report a Bug: the window, what it puts into the file, and drafts of now and before.
Invented heroes only."""

import logging
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

import coach_world as world
from draftiqe7.__main__ import main
from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Kind, Side
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.report.file import Category, load
from draftiqe7.report.shown import new_token
from draftiqe7.roster import Readiness
from draftiqe7.ui import report_dialog
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.report_dialog import HEROES_INSIDE, ReportDialog
from draftiqe7.ui.report_picture import PictureError, attachment, read_picture


@pytest.fixture
def open_window(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **more: QMessageBox.StandardButton.Close)

    def _open(size=(1366, 768), **more):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path, **more)
        window.resize(*size)
        window.show()
        QTest.qWait(30)
        opened.append((window, connection))
        return window

    yield _open
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def with_heroes(window):
    profile = window.current_profile_id()
    for number in range(1, 13):
        window._repo.set_readiness(profile, f"sample:{number}", Readiness.READY)
    window._show_selected()
    return window


def read(dialog):
    """Press Next and wait until the draft is written down."""
    dialog.next_button.click()
    for _ in range(300):
        if dialog.pages.currentIndex() == 1:
            return dialog.file
        QTest.qWait(20)
    raise AssertionError("The second page did not come")


def test_only_what_was_read_is_saved(open_window, tmp_path):
    window = with_heroes(open_window())
    dialog = window.report_dialog()
    assert dialog.windowTitle() == "Report a Bug" and dialog.next_button.isEnabled()
    dialog.categories[Category.WISH].click()
    assert not dialog.next_button.isEnabled()  # a wish needs its words
    dialog.written.setPlainText("A larger clock. Write to a@example.org")
    dialog.shot_button.click()
    file = read(dialog)
    assert file.names == ("report.txt", "about.txt", "heroes.txt", "log.txt", "picture.png")
    for part in file.parts:
        if part.text is not None:
            assert dialog.previews[part.name].toPlainText() == part.text
            assert dialog.previews[part.name].isReadOnly()
    assert dialog.previews["picture.png"]._picture.toImage().size() == QImage.fromData(
        file.parts[-1].content).size()
    assert "Wish" in file.parts[0].text and "a@example.org" not in file.parts[0].text
    assert "Statistics" in file.parts[1].text or "Updates, " in file.parts[1].text
    assert dialog.notice.text() == HEROES_INSIDE
    assert dialog.save_to(tmp_path / "r.zip") and load(tmp_path / "r.zip") == file
    assert not dialog.notice.isVisibleTo(dialog) and dialog.folder_button.isVisibleTo(dialog)
    assert dialog.where.text() == "r.zip" and not dialog.save_button.isVisibleTo(dialog)


def test_every_part_can_be_taken_out(open_window, tmp_path):
    dialog = with_heroes(open_window()).report_dialog()
    dialog.written.setPlainText("x")
    dialog.shot_button.click()
    whole = read(dialog)
    assert "report.txt" not in dialog.out_buttons
    for name in ("heroes.txt", "picture.png", "log.txt", "about.txt"):
        dialog.out_buttons[name].click()
        assert name not in dialog.previews and name not in dialog.file.names
    assert dialog.file.parts == whole.parts[:1]  # the text did not change
    assert not dialog.notice.isVisibleTo(dialog)  # nothing about own heroes any more
    dialog.back_button.click()
    assert read(dialog).names == ("report.txt",)  # and they stay out
    dialog.save_to(tmp_path / "r.zip")
    assert load(tmp_path / "r.zip").names == ("report.txt",)


def play(page, *numbers):
    for number in numbers:
        assert page.advice is not None
        page.enter(f"sample:{number}")


def draft_in(dialog):
    return next(part.text for part in read(dialog).parts if part.name == "draft.txt")


def test_the_open_draft_is_chosen_already(open_window):
    window = with_heroes(open_window())
    play(window.draft_page, 31, 32, 33, 34, 1)
    dialog = window.report_dialog()
    assert dialog.draft.currentText() == "The draft on the screen"
    text = draft_in(dialog)
    assert text.count("As it stood on the screen.") == 3 and "Worked out again" not in text
    assert "Me, pick: Sample Hero 01" in text


def ended(window, *numbers):
    """Play a draft to somewhere and put it into the history."""
    play(window.draft_page, *numbers)
    window._connection.execute("UPDATE drafts SET ended = 1")
    window._connection.commit()
    window.draft_page._begin_anew()
    return window.draft_page._drafts.history(window.current_profile_id())[0].id


def test_an_earlier_draft_can_be_chosen(open_window):
    window = with_heroes(open_window())
    ended(window, 31, 32, 33, 34, 1)
    later = window.report_dialog()
    assert later.draft.count() == 2 and later.draft.currentIndex() == 0  # asked for, not taken
    assert "no result" in later.draft.itemText(1)
    assert "draft.txt" not in read(later).names
    later.back_button.click()
    later.draft.setCurrentIndex(1)
    text = draft_in(later)
    assert text.startswith("Played: ") and text.count("As it stood on the screen.") == 3
    later.out_buttons["draft.txt"].click()
    assert later.draft.currentIndex() == 0


def test_a_draft_is_reported_from_the_list_with_two_taps(open_window, monkeypatch):
    window = with_heroes(open_window())
    ended(window, 31, 32, 33, 34, 1)
    ended(window, 35, 36, 33, 34, 2)
    opened = []
    monkeypatch.setattr(ReportDialog, "exec", lambda self: opened.append(self))
    history = window.draft_page.history_dialog()
    history.table.clearSelection()
    assert history.report_button.isVisibleTo(history) and not history.report_button.isEnabled()
    history.table.selectRow(1)  # the older one
    history.report_button.click()
    assert "sample:31" in draft_in(opened[0]) and "sample:35" not in draft_in(opened[0])


def test_what_stood_on_the_screen_is_still_known_after_a_restart(open_window, tmp_path):
    window = with_heroes(open_window())
    play(window.draft_page, 31, 32, 33, 34, 1)
    before = draft_in(window.report_dialog())
    window.close()
    page = (window := open_window()).draft_page
    assert len(page.draft.actions) == 5
    window._repo.set_readiness(window.current_profile_id(), "sample:12", Readiness.PLANNED)
    again = draft_in(window.report_dialog())
    assert again.count("As it stood on the screen.") == 3 and "Worked out again" not in again
    assert again.split("What the app suggested")[1] == before.split("What the app suggested")[1]
    assert len(list((tmp_path / "shown").iterdir())) == 1


def test_correcting_an_old_draft_does_not_change_what_was_suggested(open_window):
    window = with_heroes(open_window())
    number = ended(window, 31, 32, 33, 34, 1)
    page = window.draft_page
    page._drafts.reopen(window.current_profile_id(), number)
    page.show_reopened()
    page._include_built = True
    page._show_advice()
    page.choose_slot(Kind.PICK, Side.MINE, 0)
    page.enter("sample:2")
    assert page._before is not None
    window.shown.keep()
    text = draft_in(window.report_dialog())
    assert text.count("As it stood on the screen.") == 3 and "Me, pick: Sample Hero 02" in text


def test_the_file_goes_with_the_draft(open_window, tmp_path, monkeypatch):
    window = with_heroes(open_window())
    ended(window, 31, 32, 33, 34, 1)
    ended(window, 35, 36, 33, 34, 2)
    window.shown.keep()
    window.shown.wait()
    assert len(list((tmp_path / "shown").iterdir())) == 2
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args: QMessageBox.StandardButton.Yes)
    history = window.draft_page.history_dialog()
    history.table.selectRow(0)
    history.delete_button.click()
    window.shown.wait()
    assert len(list((tmp_path / "shown").iterdir())) == 1
    window.create_profile("Another")
    window.profiles.setCurrentIndex(window.profiles.findText("My profile"))
    window.delete_profile()  # takes its drafts along
    window.shown.wait()
    assert not list((tmp_path / "shown").iterdir())


def test_practice_leaves_nothing_behind(open_window, tmp_path):
    window = with_heroes(open_window())
    play(window.draft_page, 31, 32)
    token = window.draft_page.token
    window.draft_page.practice.start()
    window.draft_page.practice.begin(Side.MINE)
    play(window.draft_page, 32)
    assert window.draft_page.token is None
    assert "Practice draft" in draft_in(window.report_dialog())
    window.draft_page.practice.stop()
    assert window.draft_page.token == token
    window.shown.keep()
    window.shown.wait()
    assert [path.name for path in (tmp_path / "shown").iterdir()] == [f"{token}.json.gz"]


def test_a_broken_draft_does_not_prevent_the_report(open_window, monkeypatch):
    window = with_heroes(open_window())
    window.draft_page.advice
    window.draft_page.enter("sample:31")
    monkeypatch.setattr(window.draft_page._coach, "advise", lambda *_: 1 / 0)
    window.draft_page.token = new_token()
    monkeypatch.setattr("draftiqe7.ui.report_drafts.data_text", lambda window: 1 / 0)
    dialog = window.report_dialog()
    dialog.written.setPlainText("x")
    parts = {part.name: part.text for part in read(dialog).parts}
    assert "could not be written (ZeroDivisionError)" in parts["draft.txt"]
    assert "could not be read (ZeroDivisionError)" in parts["about.txt"]


def test_the_save_window_begins_on_the_desktop_with_a_telling_name(open_window, monkeypatch):
    dialog = open_window().report_dialog()
    dialog.written.setPlainText("x")
    read(dialog)
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *args: asked.append(args[2]) or ("", ""))
    dialog.save_button.click()
    assert "DRAFTIQ report 20" in asked[0] and asked[0].endswith(".zip")
    assert dialog.saved is None  # cancelled


def test_a_failure_while_saving_is_said_and_nothing_is_lost(open_window, tmp_path):
    dialog = open_window().report_dialog()
    dialog.written.setPlainText("x")
    read(dialog)
    assert not dialog.save_to(tmp_path / "missing" / "r.zip")
    assert "Try another folder" in dialog.notice.text() and dialog.save_button.isEnabled()


def test_closing_asks_before_a_text_is_lost(open_window, monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: asked.append(args)
                        or QMessageBox.StandardButton.Cancel)
    dialog = open_window().report_dialog()
    dialog.show()
    dialog.written.setPlainText("a long text")
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert asked and dialog.isVisible()
    read(dialog)
    dialog.save_to(tmp_path / "r.zip")
    dialog.reject()
    assert len(asked) == 1 and not dialog.isVisible()


def test_show_the_file_selects_it_on_windows(monkeypatch, tmp_path):
    started, opened = [], []
    monkeypatch.setattr(subprocess, "Popen", started.append)
    monkeypatch.setattr(report_dialog.QDesktopServices, "openUrl", opened.append)
    path = tmp_path / "DRAFTIQ report, a & b.zip"
    monkeypatch.setattr(sys, "platform", "win32")
    report_dialog.show_file(path)
    assert started[0].endswith(f'explorer.exe" /select,"{path}"') and not opened
    monkeypatch.setattr(sys, "platform", "linux")
    report_dialog.show_file(path)
    assert Path(opened[0].toLocalFile()) == tmp_path


def test_a_chosen_picture_loses_everything_but_what_is_seen(tmp_path):
    image = QImage(3000, 1000, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    image.setText("Comment", "taken at Invented Street 7")
    image.save(str(tmp_path / "Invented Person.png"))
    assert b"Invented Street" in (tmp_path / "Invented Person.png").read_bytes()
    made = attachment(read_picture(tmp_path / "Invented Person.png"))
    assert made.name == "picture.png" and b"Invented" not in made.content
    small = QImage.fromData(made.content)
    assert (small.width(), small.height()) == (2200, 733) and not small.textKeys()
    (tmp_path / "text.png").write_text("not a picture")
    for wrong in ("text.png", "missing.png"):
        with pytest.raises(PictureError):
            read_picture(tmp_path / wrong)


@pytest.mark.parametrize("size", [(1080, 1880), (1366, 768), (640, 1040)])
def test_the_windows_fit(open_window, size):
    window = with_heroes(open_window(size=size))
    dialog = window.report_dialog()
    dialog.written.setPlainText("x")
    dialog.show()
    QTest.qWait(30)
    for page in (0, 1):
        assert dialog.width() <= size[0] and dialog.height() <= size[1]
        for button in (dialog.next_button, dialog.file_button) if page == 0 else (
                dialog.back_button, dialog.save_button):
            right = button.mapTo(dialog, QPoint(button.width(), button.height()))
            assert right.x() <= dialog.width() and right.y() <= dialog.height()
        read(dialog)
        QTest.qWait(30)


def test_the_review_shows_filtered_text(open_window, tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("saved Secret Squad a@b.org\n", encoding="utf-8")
    window = open_window()
    window.create_profile("Secret Squad")
    dialog = window.report_dialog()
    dialog.written.setPlainText("I opened Secret Squad")
    shown = "".join(part.text for part in read(dialog).parts)
    assert "Secret Squad" not in shown and "a@b.org" not in shown
    assert "I opened <profile>" in shown


def test_screenshot_covers_the_profile_name(open_window):
    window = open_window()
    window.create_profile("Secret Squad")
    QTest.qWait(30)
    picture = window.screenshot().toImage()
    ratio = picture.devicePixelRatio()
    corner = window.profiles.mapTo(window, QPoint(0, 0))
    for x in range(2, window.profiles.width() - 2, 7):
        for y in range(2, window.profiles.height() - 2, 3):
            point = (corner + QPoint(x, y)) * ratio
            assert picture.pixelColor(point) == QColor("#808080")


def test_reporting_changes_no_saved_data(open_window, tmp_path):
    window = open_window()
    before = list(window._connection.iterdump())
    dialog = window.report_dialog()
    read(dialog)
    dialog.save_to(tmp_path / "a.zip")
    assert list(window._connection.iterdump()) == before


def test_crash_notice_appears_only_after_a_crash(open_window):
    assert open_window().crash_notice.isHidden()
    assert not open_window(previous_session_crashed=True).crash_notice.isHidden()


def test_a_report_can_be_made_when_the_app_cannot_start(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    (tmp_path / "user.db").write_bytes(b"not a database" * 100)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: QMessageBox.StandardButton.Save)
    opened = []
    monkeypatch.setattr(ReportDialog, "exec", lambda self: opened.append(self))
    assert main(run_event_loop=False) == 1
    assert opened[0].draft.count() == 1  # no drafts, no heroes, and it works all the same
    log = next(part.text for part in read(opened[0]).parts if part.name == "log.txt")
    assert "DatabaseError" in log
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
