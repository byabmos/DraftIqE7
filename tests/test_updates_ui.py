"""The updates in the real window: new data without a restart, and the settings screen."""

import sqlite3

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QMessageBox, QWidget

from draftiqe7.data_pack import make_pack
from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import load_hero_database
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.updates_section import moment
from draftiqe7.updates import service
from draftiqe7.updates.channel import Found
from draftiqe7.updates.service import Updates
from draftiqe7.updates.statistics import StatsChannel
from test_updates import START, add_hero, clock, no_network, server, web  # noqa: F401 (fixtures)
from test_visuals import large_text  # noqa: F401 (a fixture)


@pytest.fixture
def opened(tmp_path, server, clock, monkeypatch):  # noqa: F811
    monkeypatch.setattr("draftiqe7.updates.channel.TRIES", 1)
    # These tests are about hero data. The statistics have their own.
    monkeypatch.setattr(StatsChannel, "find", lambda *_: Found(False))
    windows = []

    def _open():
        catalog, problem = load_hero_database(tmp_path)
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(
            connection, catalog, tmp_path, data_problem=problem,
            make_updates=lambda *a, **k: Updates(*a, **k, now=clock, ask=server, packaged=True))
        window.hero_channel._now = clock
        window.show()
        windows.append((window, connection))
        return window

    yield _open
    for window, connection in windows:
        window.close()
        window.deleteLater()
        connection.close()


def settle(window):
    updates = window.updates
    for _ in range(20):
        if updates._job is None:
            QApplication.processEvents()
            return
        updates._thread.join(20)
        updates._empty()
    raise AssertionError("the updates never end")


def by_itself(window, clock):  # noqa: F811
    clock.forward(days=1)
    window.updates._look()
    settle(window)


@pytest.fixture
def window(opened):
    """With data, collected with the button that a new player sees."""
    window = opened()
    QTest.mouseClick(window.collect_button, Qt.MouseButton.LeftButton)
    settle(window)
    return window


def names(window):
    table = window.roster_page.table
    return [table.item(row, 0).text() for row in range(table.rowCount())]


def test_a_new_player_is_offered_the_data_with_its_size(opened, server):  # noqa: F811
    window = opened()
    assert "140 MB" in window.data_notice.text() and "140 MB" in window.collect_button.text()
    window.updates.start()
    window.updates._look()
    assert server.asked == []  # nothing before the player agrees
    QTest.mouseClick(window.collect_button, Qt.MouseButton.LeftButton)
    assert window.shown_page() is window.settings_page
    assert not window.updates_section.bar.isHidden()
    settle(window)
    assert window.data_notice.isHidden() and window.offer.isHidden()
    assert len(names(window)) == 5


def test_a_new_hero_appears_in_the_open_window_unowned_with_its_portrait(
        window, server, clock):  # noqa: F811
    roster = window.roster_page
    roster.readiness["e7:c1901"].setCurrentIndex(1)
    window._repo.set_playstyles(window.current_profile_id(), [Playstyle.CONTROL])
    before = "\n".join(window._connection.iterdump())
    file = window._directory / "user.db"
    content = file.read_bytes()
    add_hero(server)
    by_itself(window, clock)
    assert "Newcomer" in names(window)
    page = window.roster_page
    row = names(window).index("Newcomer")
    assert page.table.item(row, 5).text() == "No: not owned"
    assert "no portrait" not in page.table.item(row, 0).toolTip()
    assert page.readiness["e7:c1901"].currentData() == Readiness.READY.value
    assert Playstyle.CONTROL in window._repo.playstyles(window.current_profile_id())
    window.draft_page.search.setText("newc")
    assert [choice.hero.name for choice in window.draft_page.model.items] == ["Newcomer"]
    assert window.art is window.draft_page._art and window.pictures is page.pictures
    assert "\n".join(window._connection.iterdump()) == before and file.read_bytes() == content


def test_what_the_player_was_doing_is_still_there(window, server, clock):  # noqa: F811
    roster, draft = window.roster_page, window.draft_page
    window.resize(1111, 777)
    window.show_page(roster)
    roster.search.setText("testa")
    roster.owned_only.setChecked(False)
    roster.element_filter.setCurrentIndex(roster.element_filter.findText("Fire"))
    roster.show_hero("e7:c1901")
    roster.search.setFocus()
    draft.set_first(Side.THEIRS)
    draft.league.setCurrentIndex(2)
    draft.choose_slot(Kind.PICK, Side.MINE, 0)
    draft.search.setText("nov")
    draft.note.setText("not stored yet")
    league, chosen = draft.league.currentText(), draft._chosen
    add_hero(server)
    by_itself(window, clock)
    new, page = window.roster_page, window.draft_page
    assert new is not roster and page is not draft
    assert window.shown_page() is new and window.size().width() == 1111
    assert new.search.text() == "testa" and new.element_filter.currentText() == "Fire"
    assert not new.panel.isHidden() and new.panel.hero_id == "e7:c1901"
    assert page.draft.first is Side.THEIRS and page.league.currentText() == league
    assert page._chosen == chosen and page.search.text() == "nov"
    assert page.note.text() == "not stored yet"
    assert [window.tabs.tabText(n) for n in range(window.tabs.count())] == [
        "Home", "Heroes", "Meta", "Settings"]
    assert [name for name, _ in window.every_page()] == [
        "Roster", "Heroes", "Import", "Draft", "Mock Battle", "Arena", "Overview", "Statistics",
        "Library", "Home", "Settings", "News"]


def test_the_new_data_waits_for_the_draft_on_the_screen(window, server, clock):  # noqa: F811
    page = window.draft_page
    window.show_page(page)
    page.enter("e7:c1901")
    add_hero(server)
    by_itself(window, clock)
    assert "Newcomer" not in names(window) and window.draft_page is page
    assert "as soon as your draft has ended" in window.updates_section.notice.text()
    page.undo()
    window.updates._install()
    settle(window)
    assert "Newcomer" in names(window)


def test_the_new_data_waits_for_an_open_question(window, server, clock):  # noqa: F811
    box = QDialog(window)
    box.setModal(True)
    box.show()
    add_hero(server)
    by_itself(window, clock)
    assert "Newcomer" not in names(window)
    box.close()
    box.deleteLater()
    window.updates._install()
    settle(window)
    assert "Newcomer" in names(window)


def test_a_failure_is_seen_from_every_screen(window, server, clock):  # noqa: F811
    server.down = {"https://"}
    by_itself(window, clock)
    place = window.tabs.indexOf(window.settings_page)
    assert not window.tabs.tabIcon(place).isNull()
    assert "Heroes and pictures" in window.tabs.tabToolTip(place)
    text = window.updates_section.notice.text()
    assert "could not be reached" in text and "stays in use" in text
    server.down = set()
    clock.forward(hours=1)
    window.updates._look()
    settle(window)
    assert window.tabs.tabIcon(place).isNull() and window.updates_section.notice.isHidden()


def test_every_category_says_how_current_it_is(window, clock):  # noqa: F811
    cards = {card.channel.name: card.values for card in window.updates_section.cards}
    assert list(cards) == ["Heroes and pictures", "Skill texts", "RTA statistics", "Usual builds",
                           "Warfare Rules", "Draft rules", "Counters and synergies"]
    heroes = cards["Heroes and pictures"]
    assert heroes["In use"].text() == (
        "Version 2026-06-01: 5 heroes, 3 portraits, 3 icons; skill texts follow balance notices "
        "to 2026-09-17")
    assert heroes["Data from"].text() == "2026-06-01"
    assert "just now" in heroes["Last checked"].text()
    assert "just now" in heroes["Last successful check"].text()
    assert "Smilegate" in heroes["Sources"].text()
    assert heroes["Status"].text().startswith("Up to date. Next check: 2026-06-02 00:00")
    assert "owner" in cards["Draft rules"]["Status"].text()
    clock.forward(days=9)
    window.updates_section.refresh()
    assert "not checked for 9 days" in heroes["Status"].text()


def test_going_back_from_the_screen(window, server, clock):  # noqa: F811
    section = window.updates_section
    assert section.back_button.isHidden()
    add_hero(server)
    by_itself(window, clock)
    assert section.back_button.text() == "Go back to the previous version"
    section.back_button.click()
    settle(window)
    assert "Newcomer" not in names(window)
    assert section.back_button.text() == "Use the newest again"
    section.back_button.click()
    settle(window)
    assert "Newcomer" in names(window)


def test_the_switch_is_kept(window, opened):
    window.updates_section.automatic.setChecked(False)
    assert "nothing is checked" in window.updates_section.about.text()
    assert not window.updates.automatic
    assert not opened().updates_section.automatic.isChecked()


def test_a_switch_that_cannot_be_stored_is_put_back(window, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: said.append(a[2]))
    monkeypatch.setattr(window.updates, "set_automatic",
                        lambda on: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    window.updates_section.automatic.click()
    assert said and window.updates_section.automatic.isChecked()


def test_the_trial_on_the_screen(window, server, clock, monkeypatch):  # noqa: F811
    section, asked = window.updates_section, []
    assert "14 days" in section.trial_state.text() and section.days.isHidden()
    section.begin_button.click()
    by_itself(window, clock)
    assert section.trial_state.text().startswith("Day 1 of 14. Started on 2026-06-01")
    assert "Press Try a broken update once" in section.left.text()
    section.broken_button.click()
    settle(window)
    assert "Done: A broken update was refused" in section.parts.text()
    assert "Only 2 heroes instead of 5" in section.log.toPlainText()
    assert "4 of 4 broken updates were refused" in section.log.toPlainText()
    assert "identical" in section.log.toPlainText()
    # A hand on the updates is asked about first, because it ends the count.
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[2])
                        or QMessageBox.StandardButton.No)
    section.check_button.click()
    assert "back to day 0" in asked[-1] and len(window.updates.trial.days) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    section.check_button.click()
    settle(window)
    assert window.updates.trial.days == () and "by hand" in section.returns.text()


def test_a_pack_is_opened_from_the_screen(window, server, tmp_path, monkeypatch):  # noqa: F811
    add_hero(server)
    window.updates.check()
    settle(window)
    pack = tmp_path / "pack.zip"
    make_pack(tmp_path, pack)
    window.updates.go_back()
    settle(window)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(pack), ""))
    window.updates_section.pack_button.click()
    settle(window)
    assert "Newcomer" in names(window)


def test_adding_a_screen_is_one_line_and_it_is_made_again(window, server, clock):  # noqa: F811
    made, shown = [], []

    class Screen(QWidget):
        def __init__(self, count):
            super().__init__()
            self.typed = ""
            made.append(count)

        def load(self, profile_id):
            return f"read {profile_id}"

        def show_profile(self, profile_id, loaded):
            shown.append((profile_id, loaded))

        def state(self):
            return self.typed

        def restore(self, typed):
            self.typed = typed

    page = window.add_page("Library", lambda: Screen(len(window.catalog.heroes)), place=2)
    page.typed = "abc"
    add_hero(server)
    by_itself(window, clock)
    assert made == [5, 6] and shown == [(1, "read 1")]
    new = window.tabs.widget(2)
    assert new is not page and new.typed == "abc" and window.tabs.tabText(2) == "Library"


def test_closing_the_window_during_an_update(opened, server, clock):  # noqa: F811
    window = opened()
    window.updates.check()
    window.close()
    assert window.updates._closed
    window.updates._look()
    assert window.updates.running is None or not window.updates._thread.is_alive()


# How it looks


def clipped(section):
    """Labels whose words do not fit where they are."""
    return [label.text() for label in section.findChildren(QLabel)
            if label.isVisible() and label.wordWrap()
            and label.heightForWidth(label.width()) > label.height() + 1]


@pytest.fixture(params=[False, True], ids=["normal", "large text"])
def text(request):
    if request.param:
        request.getfixturevalue("large_text")
    return request.param


@pytest.mark.parametrize("size", [(1000, 640), (1260, 760), (1920, 1080), (3440, 1440),
                                  (1080, 1920)])
def test_the_settings_fit_every_window(text, window, server, clock, size):  # noqa: F811
    add_hero(server)
    window.updates.begin_trial()
    by_itself(window, clock)
    window.updates.try_broken()
    settle(window)
    window.show_updates()
    QApplication.processEvents()  # a strip that has just gone still counts until then
    window.resize(*size)
    for _ in range(3):
        QApplication.processEvents()
    assert (window.width(), window.height()) == size
    section, page = window.updates_section, window.settings_page
    assert page.scroll.widget().width() <= page.scroll.viewport().width()
    for child in section.findChildren(QWidget):
        if child.isVisible() and not section.log.isAncestorOf(child):
            corner = child.mapTo(section, QPoint(0, 0))
            assert corner.x() + child.width() <= section.width() + 1, child
    assert clipped(section) == []
    if size == (1000, 640):  # one below the other where it is narrow
        assert section.side.y() > section.main.y()


def test_wide_windows_show_both_halves_side_by_side(window):
    window.show_updates()
    window.resize(3440, 1440)
    QApplication.processEvents()
    section = window.updates_section
    fits = section.width() >= 190 * QFontMetricsF(section.font()).horizontalAdvance("0")
    assert (section.side.x() > section.main.x()) == fits


def test_everything_can_be_reached_by_keyboard_and_has_a_name(window):
    window.show_updates()
    section = window.updates_section
    section.automatic.setFocus()
    seen = set()
    for _ in range(30):
        seen.add(QApplication.focusWidget())
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
    for control in (section.check_button, section.pack_button, section.begin_button,
                    section.broken_button, section.log):
        assert control in seen, control
        assert control.accessibleName() or control.text()


def test_ages_are_written_out():
    assert moment("", START) == "Never"
    assert moment("2026-06-01T07:30:00+02:00", START).endswith("(90 minutes ago)")
    assert moment("2026-05-01T09:00:00+02:00", START).endswith("(31 days ago)")
    assert "clock" in moment("2027-05-01T09:00:00+02:00", START)
    assert service.AUTOMATIC == "updates_automatic"
