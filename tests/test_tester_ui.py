"""The tester version on the screen: the report window, the questions, the line in Settings."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

import coach_world as world
from draftiqe7 import edition
from draftiqe7.coach.model import Go
from draftiqe7.db.database import open_database
from draftiqe7.roster import Readiness
from draftiqe7.report.file import load
from draftiqe7.tester.questions import Group
from draftiqe7.ui import welcome
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.report_dialog import HAND_ON


@pytest.fixture
def open_window(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(edition, "_current", edition.Edition.NORMAL)
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **more: QMessageBox.StandardButton.Close)

    def _open(tester=True, size=(1366, 768)):
        if tester:
            edition.turn_on(tmp_path)
        edition.start(tmp_path)
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path)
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


def test_the_normal_edition_has_none_of_it(open_window):
    window = open_window(tester=False)
    assert window.report_dialog().windowTitle() == "Report a Bug"
    assert window.report_button.toolTip() == "Report a Bug"
    assert window.library_page.questions is None
    assert "Questions for you" not in window.settings_page.lines
    line = window.settings_page.sections["Edition"]
    assert "Edition: Normal" in window.settings_page.lines["Startup guide"].words.text()
    assert line.title.text() == "Edition: Normal"
    assert line.choose_button.isVisibleTo(line) and not line.off_button.isVisibleTo(line)


def test_the_library_asks_one_question_at_a_time_in_groups(open_window):
    window = with_heroes(open_window())
    assert "Check entries" not in window.settings_page.sections
    window._go(Go.REVIEW)
    view = window.library_page.questions
    card = view.card
    assert card.ask.id == "you-years" and not view.save_button.isVisible()
    card.buttons["Longer"].click()  # a tap is the whole answer
    assert card.ask.id == "you-league"
    card.skip_button.click()
    assert view.groups.currentText().startswith("All groups (")
    view.groups.setCurrentIndex(view.groups.findData(Group.APP))
    many = len(view.open_questions(Group.APP))
    assert card.ask.id == "app-wrong" and view.groups.currentText() == f"The app ({many})"
    card.words.setText("I have seen it")
    assert window.library_page.reviewing and window._busy()  # no new data under an answer
    card.next_button.click()
    assert card.ask.id == "app-too-often" and view.group is Group.APP
    card.search.setText("Sample Hero 07")
    QTest.keyClick(card.search, Qt.Key.Key_Return)
    given = view.answers.given
    assert given["app-wrong"].words == "I have seen it"
    assert given["app-too-often"].choice == "Sample Hero 07"
    assert view.save_button.isVisible() and "3 answered" in view.progress.text()
    view.back_button.click()
    assert card.ask.id == "app-too-often" and "app-too-often" not in given


def test_all_can_be_skipped_and_asked_again(open_window):
    window = open_window()
    window._go(Go.REVIEW)
    view = window.library_page.questions
    for one in view._all:
        view.answers.skip(one.ask)
    view._show()
    assert view.empty.isVisible() and view.empty.title == "No more questions"
    view.again_button.click()
    assert view.card.ask.id == "you-years"


def test_the_small_file_is_chosen_and_turned_off_in_settings(open_window, tmp_path, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args[2]))
    (tmp_path / edition.MARKER).write_text("damaged")
    line = open_window(tester=False).settings_page.sections["Edition"]
    assert line.title.text() == "Edition: Normal" and "damaged" in line.words.text()
    (tmp_path / "other.txt").write_text("something else")
    line.take(tmp_path / "other.txt")
    assert warned and not edition.is_marker(tmp_path / edition.MARKER)
    (tmp_path / "given.txt").write_text(edition.MARK)
    line.take(tmp_path / "given.txt")
    assert edition.is_marker(tmp_path / edition.MARKER)
    assert "open it again" in line.words.text() and not edition.is_tester()
    line = open_window().settings_page.sections["Edition"]
    assert line.title.text() == "Edition: Tester version"
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args: QMessageBox.StandardButton.Yes)
    line.off_button.click()
    assert not (tmp_path / edition.MARKER).exists()


def test_the_tour_opens_once_by_itself_also_for_who_knows_the_app(open_window):
    window = with_heroes(open_window(tester=False))
    window.care.offer_first_steps()
    assert not window.care.starting and not window.care.touring
    window = open_window()
    window.care.offer_first_steps()
    assert window.care.touring and window.care.tour.words.mark.text() == "TEST"
    window.care.tour.ask_to_leave()
    window.care.tour.words.back_button.click()
    window.care.offer_first_steps()
    assert not window.care.starting and not window.care.touring


def test_the_same_window_asks_to_hand_the_file_on(open_window, tmp_path):
    dialog = open_window().report_dialog()
    assert dialog.windowTitle() == "Report or ask"
    dialog.written.setPlainText("x")
    read(dialog)
    dialog.save_to(tmp_path / "r.zip")
    assert dialog.notice.text() == HAND_ON and dialog.folder_button.isVisibleTo(dialog)


def test_the_guide_says_how_a_report_is_handed_on():
    words = " ".join(line for _, lines in welcome.TESTER_PARTS for line in lines)
    assert HAND_ON in words and "The app sends nothing" in words
