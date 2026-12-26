"""The patch notes: the one list, and that they open once after an update. Invented heroes."""

from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import coach_world as world
from draftiqe7 import __version__, changes, edition
from draftiqe7.changes import BETTER, CHANGES, FIXED, NEW, Patch, number, since
from draftiqe7.db.database import open_database
from draftiqe7.roster import Readiness
from draftiqe7.ui import about_section, care, motion, tour_steps
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.match import Mode
from draftiqe7.updates.fingerprint import OWN_NOTES

LINES = [(patch.version, line) for patch in CHANGES for _, lines in patch.groups
         for line in lines]


@pytest.fixture
def start(tmp_path, monkeypatch):
    """The first start of 9.2.0, with invented patches."""
    opened = []
    monkeypatch.setattr(edition, "_current", edition.Edition.NORMAL)
    monkeypatch.setenv(motion.REDUCED, "1")
    monkeypatch.setattr(changes, "CHANGES", tuple(
        Patch(version, date(2027, 1, 1), f"About {version}.", (f"New in {version}.",),
              better=(f"Better in {version}.",))
        for version in ("9.3.0", "9.2.0", "9.1.0", "9.0.0", "8.9.0")))
    for module in (care, about_section):
        monkeypatch.setattr(module, "__version__", "9.2.0")

    def _start(seen=None, *, used=True, tester=False, size=(1366, 768)):
        if tester:
            edition.turn_on(tmp_path)
        edition.start(tmp_path)
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path)
        if used:
            for hero in range(1, 9):
                window._repo.set_readiness(
                    window.current_profile_id(), f"sample:{hero}", Readiness.READY)
            window.settings.set("first_steps", "left")
            window.settings.set("startup_guide_mentioned", "1")
            window._show_selected()
        if seen:
            window.settings.set(care.NEWS_SEEN, seen)
        window.resize(*size)
        window.show()
        QTest.qWait(20)
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def shown(window):
    return window.stack.currentWidget() is window.care.notes


# The list


def test_this_version_has_an_entry():
    assert CHANGES[0].version == __version__ or __version__ in [p.version for p in CHANGES], (
        f"Version {__version__} has no entry in src/draftiqe7/changes.py. Write what is new, "
        "fixed and better, in a player's words")
    patch = next(patch for patch in CHANGES if patch.version == __version__)
    assert patch.about and list(patch.groups)


def test_the_newest_is_first_and_all_since_0_9_0_are_there():
    versions = [number(patch.version) for patch in CHANGES]
    assert all(versions) and versions == sorted(set(versions), reverse=True)
    assert CHANGES[-1].version == "0.9.0"
    assert [patch.day for patch in CHANGES] == sorted(
        (patch.day for patch in CHANGES), reverse=True)


@pytest.mark.parametrize("version, line", LINES)
def test_every_line_is_short_and_a_sentence(version, line):
    assert len(line) <= changes.LONGEST, f"{version}: {len(line)} characters: {line}"
    assert line[-1] in ".!?" and line == " ".join(line.split()), line


def test_nothing_is_said_twice():
    said = [line for _, line in LINES] + [patch.about for patch in CHANGES if patch.about]
    assert len(said) == len({line.casefold() for line in said})


def test_what_came_since_a_version():
    assert [patch.version for patch in since("0.12.0", "0.12.2")] == ["0.12.2", "0.12.1"]
    assert [patch.version for patch in since(None, "0.12.2")] == ["0.12.2"]  # unknown before
    assert since("0.12.2", "0.12.2") == since("0.13.0", "0.12.2") == ()
    assert number("0.12.10") > number("0.12.9") and number("?") == number(None) == ()


# When they open


def test_they_open_once_after_an_update_with_all_that_was_missed(start):
    window = start("9.0.0")
    assert not shown(window)  # the constructor alone shows nothing
    window.care.offer_first_steps()
    notes = window.care.notes
    assert shown(window) and notes.isVisible()
    assert notes.title.text() == "Update 9.2.0" and notes.about.text() == "About 9.2.0."
    assert notes.day.text() == "1 January 2027"
    assert [patch.version for patch in notes.shown] == ["9.2.0", "9.1.0"]  # not one to come
    assert notes.folds["9.1.0"].isChecked()
    assert [group.name.text() for group in notes._groups[0].groups] == [NEW, BETTER]
    assert notes.tour_button.isHidden()
    notes.go_button.click()
    assert not shown(window) and window.shown_page() is window.home
    window.care.offer_first_steps()
    assert not shown(window)


def test_from_a_version_that_noted_nothing_the_others_lie_below(start):
    window = start()
    window.care.offer_first_steps()
    notes = window.care.notes
    assert shown(window) and [p.version for p in notes.shown] == [
        "9.2.0", "9.1.0", "9.0.0", "8.9.0"]
    assert not any(fold.isChecked() for fold in notes.folds.values())
    notes.folds["9.0.0"].click()
    assert notes._groups[2].isVisible() and not notes._groups[1].isVisible()


def test_a_new_installation_gets_its_guide_and_no_patch_notes(start):
    window = start(used=False)
    window.care.offer_first_steps()
    assert not shown(window) and window.care.starting
    window.care.leave_first_steps()
    window.care.offer_first_steps()
    assert not shown(window)


@pytest.mark.parametrize("seen", ["9.2.0", "9.3.0"])
def test_nothing_opens_for_the_same_or_an_older_version(start, seen):
    window = start(seen)
    window.care.offer_first_steps()
    assert not shown(window) and window.settings.get(care.NEWS_SEEN) == seen


def test_a_running_draft_is_never_covered_and_home_shows_them_later(start):
    window = start("9.1.0")
    page = window.draft_page
    page.set_first(world.MINE)
    assert page.enter("sample:1")
    window.care.offer_first_steps()
    window.play(Mode.WORLD_ARENA)
    QTest.qWait(20)
    window.match.leave()
    QTest.qWait(20)
    assert not shown(window)  # on Home, but the draft is still open
    page._begin_anew()
    window.show_page(window.heroes_page)
    QTest.qWait(20)
    assert not shown(window)  # and not in the middle of something else
    window.show_page(window.home)
    QTest.qWait(20)
    assert shown(window)


def test_a_guide_that_was_interrupted_goes_on_after_them(start):
    window = start("9.1.0")
    window.settings.set("first_steps", "open")
    window.settings.set("first_start_step", "check")
    window.care.offer_first_steps()
    assert shown(window) and not window.care.starting
    window.care.notes.go_button.click()
    assert window.care.starting and window.care.start.step == "check"


# In the tester version


@pytest.fixture
def places(monkeypatch):
    monkeypatch.setattr(tour_steps, "NEWS", {version: tuple(tour_steps.Step(
        f"{version} {n}", "New", "Here.", ("report",), lambda g: g.show(g.window.home))
        for n in range(3)) for version in ("9.2.0", "9.1.0")})


def test_testers_can_be_shown_the_places(start, places):
    window = start("9.0.0", tester=True)
    window.settings.set(care.TOUR, care.DONE)
    window.care.offer_first_steps()
    notes, guide = window.care.notes, window.care.tour
    assert shown(window) and not guide.running and notes.tour_button.isVisible()
    notes.tour_button.click()
    assert not shown(window)
    assert [step.key for step in guide.steps] == ["9.2.0 0", "9.2.0 1", "9.2.0 2", "9.1.0 0"]
    guide.ask_to_leave()
    guide.words.back_button.click()
    assert window.settings.get(care.TOUR) == care.DONE
    window.care.offer_first_steps()
    assert not shown(window) and not guide.running


def test_an_interrupted_tour_goes_on_after_them(start, places):
    window = start("9.1.0", tester=True)
    window.settings.set(care.TOUR, "open")
    window.care.offer_first_steps()
    assert shown(window) and window.care.notes.tour_button.isHidden()  # it comes anyway
    window.care.notes.go_button.click()
    assert window.care.tour.running


@pytest.mark.parametrize("guide, comes", [("left", False), ("open", True)])
def test_who_had_the_tester_version_without_a_tour(start, places, guide, comes):
    window = start(tester=True)
    window.settings.set(care.GREETED, "1")
    window.settings.set("first_steps", guide)
    window.settings.set("first_start_step", "check")
    window.care.offer_first_steps()
    notes = window.care.notes
    assert shown(window) and notes.tour_button.isVisible() is not comes
    notes.go_button.click()
    assert window.care.tour.running is comes
    window.care.tour.end()
    window.care.offer_first_steps()
    assert window.care.tour.running is comes and not shown(window)


# Looking back, the keys and the shape


def test_settings_leads_to_all_of_them_and_back(start):
    window = start("9.2.0")
    window.show_page(window.settings_page)
    line = window.settings_page.lines["What is new"]
    line._controls.findChildren(type(window.care.first.button))[0].click()
    notes = window.care.notes
    assert shown(window) and len(notes.shown) == 4 and notes.tour_button.isHidden()
    assert QApplication.focusWidget() is notes.go_button
    assert "New in 9.2.0." in notes.go_button.accessibleDescription()
    QTest.keyClick(notes.go_button, Qt.Key.Key_Escape)
    assert not shown(window) and window.shown_page() is window.settings_page


def test_the_keys_scroll_and_enter_goes_on(start):
    window = start("8.9.0", size=(640, 640))
    window.care.offer_first_steps()
    notes = window.care.notes
    QTest.qWait(30)
    bar = notes.area.verticalScrollBar()
    assert bar.maximum() > 0 and bar.value() == 0
    QTest.keyClick(notes.go_button, Qt.Key.Key_PageDown)
    assert bar.value() > 0
    QTest.keyClick(notes.go_button, Qt.Key.Key_Return)
    assert not shown(window)


@pytest.mark.parametrize("size", [(640, 640), (640, 1040), (1366, 768), (1080, 1880),
                                  (3440, 1440)])
def test_the_real_ones_fit_every_window(start, monkeypatch, size):
    window = start("9.2.0", size=size)
    notes = window.care.notes
    monkeypatch.setattr(changes, "CHANGES", CHANGES)
    window.care._open_notes(CHANGES, len(CHANGES), None)
    QTest.qWait(40)
    assert (window.width(), window.height()) == size
    assert notes.go_button.isVisible() and notes.rect().contains(notes.go_button.geometry())
    end = 0
    for groups in notes._groups:
        for group in groups.groups:
            assert group.width() <= notes.area.viewport().width()
            for line in group.lines:
                assert line.height() >= line.heightForWidth(line.width())
        end = groups.mapTo(notes.area.widget(), groups.rect().bottomLeft()).y()
    assert 0 <= notes.area.widget().height() - end < max(200, notes.area.height())  # no emptiness
    kinds = {group.name.text() for groups in notes._groups for group in groups.groups}
    assert kinds == {NEW, FIXED, BETTER}


def test_what_was_shown_is_no_change_of_the_players_data():
    assert care.NEWS_SEEN in OWN_NOTES
