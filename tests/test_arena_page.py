"""The Arena page in the window, from the first defender to the next defence. Invented heroes."""

import sqlite3
from dataclasses import replace
from datetime import date

import pytest
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from draftiqe7.db.arena import Week
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.roster import Readiness
from draftiqe7.ui.arena_page import STRONGER, What
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.report_drafts import cases
from stats_samples import sid
from test_coach_fight import world

REVIVES = "Revives a dead ally."
NO_REVIVAL = "All Heroes cannot revive and cannot be granted immortality."
COUNTERS = "When attacked, has a 30% chance to counterattack."
CATALOG = world({1: REVIVES, 2: COUNTERS, 15: NO_REVIVAL}, {3: "Ice", 16: "Earth"},
                names={4: "Sample Hero with a Most Uncommonly Long Name"})
DEFENCE = (1, 2, 3, 4)
MINE = range(11, 21)


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(ready=MINE, size=(1366, 768), catalog=CATALOG):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path)
        for number in ready:
            window._repo.set_readiness(window.current_profile_id(), sid(number),
                                       Readiness.READY)
        window.resize(*size)
        window.show_page(window.arena_page)
        window.show()
        QTest.qWait(10)
        opened.append((window, connection))
        return window

    def _stop():
        while opened:
            window, connection = opened.pop()
            window.close()
            window.deleteLater()
            connection.close()

    _start.stop = _stop
    yield _start
    _stop()


def enter(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.picker.search, f"Sample Hero {number:02}" if number != 4 else "Most")
        QTest.keyClick(page.picker.search, Qt.Key.Key_Return)
    return page.advice


def team(page):
    return set(page._at_places())


def said(page):
    page.advice
    return " | ".join(page.lines.said())


def results(page):
    return [(one.won, one.lost) for one in page._store.against(
        page._profile_id, [sid(n) for n in DEFENCE])]


def test_from_the_first_defender_to_the_next_defence(start):
    page = start().arena_page
    assert page.title.text() == "Who defends?" and page.picker.search.hasFocus()
    assert page.body.isHidden() and page.foot.isHidden()
    enter(page, 1)
    assert page.title.text() == "Who else defends?" and page.body.isVisible()
    assert None not in team(page) and sid(15) in team(page)  # advice from the first one on
    assert "Sample Hero 01 can revive others. Answer: Sample Hero 15 in this team." in said(page)
    assert page.won_button.isHidden() or page.foot.isHidden()
    enter(page, 2, 3, 4)
    assert page.picker.isHidden() and page.won_button.isVisible()
    assert "Sample Hero 02 counterattacks. None of your Ready heroes has an answer." in said(page)
    assert f"{STRONGER}: Sample Hero 02 may counterattack" in said(page)
    assert page.next_button.isHidden()
    used = team(page)
    page.won_button.click()
    assert page.title.text() == "Won" and team(page) == used and results(page) == [(1, 0)]
    assert "1 won, 0 lost" in said(page) and page.won_button.isHidden()
    page.next_button.click()
    assert page.title.text() == "Who defends?" and page.fight.defence == ()
    assert page.picker.search.hasFocus() and not page._back


def test_a_result_taken_back_is_gone(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    page.lost_button.click()
    assert page.title.text() == "Lost" and results(page) == [(0, 1)]
    page.undo_button.click()
    page.advice
    assert results(page) == [] and page.lost_button.isVisible() and len(page.fight.defence) == 4
    page.undo_button.click()
    assert len(page.fight.defence) == 3 and page.picker.isVisible()


def test_a_defender_can_be_corrected(start):
    page = start().arena_page
    enter(page, 5, 2)
    page.defence_view.seats[0].click()
    assert page.picker.title.text() == "Who is it instead of Sample Hero 05?"
    enter(page, 1)
    assert page.fight.defence == (sid(1), sid(2))
    assert page.asking == (What.DEFENDER, 2)  # and on with the third
    page.defence_view.seats[1].click()
    QTest.keyClick(page.picker.search, Qt.Key.Key_Escape)
    assert page.asking == (What.DEFENDER, 2) and page.fight.defence == (sid(1), sid(2))


def test_the_result_belongs_to_the_team_really_used(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    before = page._at_places()
    page.team_view.seats[1].click()
    assert page.asking == (What.ATTACKER, 1) and page.body.isHidden() and page.foot.isHidden()
    assert page.picker.found()[0].id in page._pool  # the own Ready heroes first
    enter(page, 30)  # neither Ready nor suggested
    assert team(page) == (set(before) - {before[1]}) | {sid(30)}
    assert page.title.text() == "Your team"
    page.lost_button.click()
    (record,) = page._store.against(page._profile_id, page.fight.defence)
    assert set(record.team) == team(page) and record.lost == 1


def test_another_team_and_back(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    first = team(page)
    assert page.more_button.text() == "Another team (1 of 3)"
    page.more_button.click()
    second = team(page)
    assert len(first - second) >= 2 and page.more_button.text() == "Another team (2 of 3)"
    page.team_view.seats[0].click()
    enter(page, 30)
    assert page.more_button.text() == "Back to the suggestion"
    page.more_button.click()
    assert team(page) == first


def test_own_results_stand_beside_the_team_and_the_lost_ones_too(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    suggested = tuple(page._at_places())
    good = tuple(sorted(page._pool - set(suggested)))[:4]
    for won in (True, True, False, True):
        page._store.add(page._profile_id, page.fight.defence, good, won)
    page._store.add(page._profile_id, page.fight.defence, suggested, False)
    page.next_defence()
    enter(page, 4, 3, 2, 1)  # in any order
    assert team(page) == set(good)
    assert "Your own battles: Against this defense you won 3 of 4 with this team." in said(page)
    rows = [page._before.itemAt(n).layout() for n in range(1, page._before.count())]
    assert [row.itemAt(0).widget().text().rpartition(": ")[2] for row in rows] == [
        "0 won, 1 lost", "3 won, 1 lost"]
    rows[0].itemAt(1).widget().click()  # use the one that lost
    page.advice
    assert team(page) == set(suggested) and "0 won, 1 lost" in said(page)


def test_the_last_result_with_a_team_can_be_deleted(start, monkeypatch):
    page = start().arena_page
    enter(page, *DEFENCE)
    page._store.add(page._profile_id, page.fight.defence, page._at_places(), False)
    page._think()
    page.advice
    drop = page._before.itemAt(1).layout().itemAt(1).widget()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No)
    drop.click()
    assert results(page) == [(0, 1)]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    drop.click()
    page.advice
    assert results(page) == [] and page.before.isHidden()


def test_the_attack_guide_is_shown_as_the_players_entry(start):
    page = start().arena_page
    page.today = lambda: date(2026, 12, 25)
    enter(page, *DEFENCE)
    assert page.guide_form.isHidden()
    page.guide_button.click()
    page.attackers[0].click()
    enter(page, 21, 22, 23, 24)  # one place after the other
    assert page.guide_form.isVisible() and not page.guide_keep.isEnabled()
    page.win_rate.setValue(71.3)
    page.matches.setValue(1340)
    page.guide_keep.click()
    page.advice
    inside = page.guide_rows.itemAt(0).widget().layout()
    assert inside.itemAt(1).widget().text() == (
        "71.3% of 1,340 matches, by the Attack Guide, entered on 2026-12-25")
    assert results(page) == [] and page.guide_form.isHidden()
    inside.itemAt(0).layout().itemAt(1).widget().click()  # use this team
    page.advice
    assert team(page) == {sid(n) for n in (21, 22, 23, 24)}


def test_the_week_is_asked_quietly_and_once(start):
    page = start().arena_page
    page.today = lambda: date(2026, 12, 25)
    page._render()
    assert page.week.isVisible() and page.week_keep.isVisible()
    page.week_leave.click()
    assert not page.week_keep.isVisible() and "not entered" in page.week_said.text()
    page.week_change.click()
    page.week_won.setValue(5)
    page.week_lost.setValue(2)
    page.week_keep.click()
    assert "5 won, 2 lost" in page.week_said.text()
    assert page._store.week(page._profile_id, date(2026, 12, 21)) == Week("2026-12-21", 5, 2)
    enter(page, 1)
    assert page.week.isHidden()  # never while a battle is on the page
    page.next_defence()
    page.today = lambda: date(2026, 12, 28)
    page._render()
    assert page.week_keep.isVisible()


def test_the_own_defense_team_is_kept_at_its_places(start):
    page = start().arena_page
    page.home_button.click()
    assert page.title.text() == "My Defense Team" and page.defence_view.isHidden()
    page.team_view.seats[2].click()
    assert page.picker.title.text() == "Who stands at the place Bottom?"
    enter_one = page.picker.chosen.emit
    enter_one(sid(12))
    assert page._store.defence(page._profile_id) == (None, None, sid(12), None)
    assert page.asking == (What.OWN_DEFENCE, 0)  # on with an empty place
    page.picker.back_button.click()
    page.home_back.click()
    assert page.title.text() == "Who defends?"


# States


def test_without_hero_data_it_says_so(start):
    page = start(ready=(), catalog=replace(CATALOG, heroes=())).arena_page
    assert page.empty.isVisible() and page.title.isHidden() and page.week.isHidden()


def test_fewer_than_four_ready_heroes(start):
    window = start(ready=(11, 12))
    page = window.arena_page
    enter(page, *DEFENCE)
    assert team(page) == {None} and not page.won_button.isEnabled()
    assert "You need four heroes marked Ready. You have 2." in said(page)
    assert "can revive others. None of your Ready heroes has an answer." in said(page)
    page.team_view.seats[0].click()
    enter(page, 11, 12, 13, 14)  # who was used can still be said
    assert team(page) == {sid(n) for n in (11, 12, 13, 14)} and page.won_button.isEnabled()
    page.next_defence()
    enter(page, *DEFENCE)
    page.roster_button.click()
    assert window.shown_page() is window.heroes_page
    for number in (13, 14, 15):
        window._repo.set_readiness(window.current_profile_id(), sid(number), Readiness.READY)
    window.show_page(page)  # what was changed there counts at once
    page.advice
    assert None not in team(page) and page.won_button.isEnabled()


def test_an_unknown_defender_is_entered_by_name_and_nothing_is_claimed(start):
    page = start().arena_page
    QTest.keyClicks(page.picker.search, "Brand New")
    assert page.picker.new_button.text() == "Enter “Brand New” by name"
    page.picker.new_button.click()
    page.advice
    assert page.fight.defence == ("unlisted:Brand New",) and None not in team(page)
    assert "Nothing is known about Brand New, so nothing is said" in said(page)
    enter(page, 1, 2, 3)
    page.won_button.click()
    page.next_button.click()
    assert "unlisted:Brand New" in page._store.seen(page._profile_id)
    QTest.keyClicks(page.picker.search, "brand new")  # the same hero again, however written
    page.picker.new_button.click()
    assert page.fight.defence == ("unlisted:Brand New",)


def test_the_same_hero_on_both_sides(start):
    page = start(ready=(1, 2, 3, 4)).arena_page
    enter(page, *DEFENCE)
    assert team(page) == {sid(n) for n in DEFENCE}
    page.won_button.click()
    assert results(page) == [(1, 0)]


def test_the_filters_and_heroes_met_before(start):
    page = start().arena_page
    page.picker.element.setCurrentIndex(page.picker.element.count() - 1)
    page._store.add(page._profile_id, [sid(n) for n in (37, 38, 39, 40)],
                    [sid(n) for n in (1, 2, 3, 4)], True)
    page.next_defence()
    assert page.picker.element.currentIndex() == 0  # an old filter would hide heroes
    assert {hero.id for hero in page.picker.found()[:4]} == {sid(n) for n in (37, 38, 39, 40)}
    page.picker.tiles.tapped.emit(page.picker.tiles.item(0))
    page.defence_view.seats[0].click()
    assert page.fight.defence == (sid(37),)
    assert sid(37) not in {hero.id for hero in page.picker.found()}


# With the rest of the app


def test_each_profile_has_its_own(start):
    window = start()
    page = window.arena_page
    enter(page, *DEFENCE)
    page.won_button.click()
    first = window.current_profile_id()
    window.create_profile("Second")
    assert page.fight.defence == () and not page._pool
    enter(page, *DEFENCE)
    assert page._records == ()
    window._reload_profiles(first)
    enter(page, *DEFENCE)
    assert [(one.won, one.lost) for one in page._records] == [(1, 0)]


def test_new_hero_data_keeps_the_battle(start):
    window = start()
    old = window.arena_page
    enter(old, 1, 2, 3)
    window.use_catalog(CATALOG)
    page = window.arena_page
    assert page is not old and page.fight.defence == (sid(1), sid(2), sid(3))
    page.undo()
    assert len(page.fight.defence) == 2


def test_nothing_reaches_the_drafts_nor_a_problem_report(start):
    window = start()
    page = window.arena_page
    enter(page, *DEFENCE)
    page.won_button.click()
    assert DraftRepository(window._connection).history(window.current_profile_id()) == []
    assert not window.draft_page.draft.actions
    report = window.report_dialog()._report
    told = report.about + report.log + report.crash + "".join(
        case.write(lambda: False) for case in cases(window.draft_page))
    assert "Sample Hero 01" not in told and "sample:1" not in told


def test_a_result_that_cannot_be_kept_is_not_shown_as_kept(start, monkeypatch):
    page = start().arena_page
    enter(page, *DEFENCE)
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args))

    def refuse(*_):
        raise sqlite3.OperationalError("locked")

    monkeypatch.setattr(page._store, "add", refuse)
    page.won_button.click()
    assert warned and page.fight.kept is None and page.won_button.isVisible()


@pytest.mark.parametrize("size", [(1080, 1880), (1366, 768), (640, 1040), (1000, 640),
                                  (2560, 1440)])
def test_everything_is_in_reach_in_every_window(start, size):
    window = start(size=size)
    page = window.arena_page

    def nothing_sticks_out():
        QTest.qWait(1)
        assert (window.width(), window.height()) == size
        for part in (page.defence_view, page.so_far, page.picker, page.body, page.won_button, page.lost_button,
                     page.more_button, page.next_button, page.week, page.week_keep):
            if part.isVisible():
                right = part.mapTo(page, part.rect().bottomRight())
                assert right.x() <= page.width() and right.y() <= page.height()
        if page.body.isVisible():
            assert page.body.widget().width() <= page.body.viewport().width()
        assert page.area.verticalScrollBar().maximum() == 0
        assert page.defence_view.width() >= 280 and page.defence_view.height() >= 200

    nothing_sticks_out()
    for number in DEFENCE:
        enter(page, number)
        nothing_sticks_out()
    page.guide_button.click()
    nothing_sticks_out()
    page.won_button.click()
    nothing_sticks_out()


def test_every_control_has_a_name_and_a_line_says_where_it_comes_from(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    for control in (*page.defence_view.seats, *page.team_view.seats, *page.attackers, page.win_rate,
                    page.matches, page.week_won, page.week_lost, page.picker.search):
        assert control.accessibleName()
    assert page.defence_view.seats[0].accessibleName() == (
        "Front: Sample Hero 01. Take it up to move or correct it")
    assert page.team_view.seats[0].accessibleName().startswith("Front: Sample Hero")
    line = next(line for line in page.lines.lines if line.line.caption == STRONGER)
    line.click()
    assert page.lines.why.isVisible() and COUNTERS in page.lines.why.text()
    line.click()
    assert page.lines.why.isHidden()


def test_it_never_speaks_of_a_chance(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    page.won_button.click()
    page.advice
    words = " ".join([said(page), page.title.text(), page.sentence.text(),
                      *(line.line.why for line in page.lines.lines if line.line)]).casefold()
    assert "chance to win" not in words and "will win" not in words and "beats" not in words


def test_the_page_takes_no_faces_and_no_keys_before_it_is_seen(start):
    window = start()
    page, asked = window.arena_page, []
    real = window.pictures.icon
    window.show_page(window.roster_page)
    window.roster_page.load_faces()  # it reads its own ones while it is in view
    window.pictures.icon = lambda hero: asked.append(hero.id) or real(hero)
    page.next_defence()
    QTest.qWait(20)
    assert not set(asked) and not page.picker.search.hasFocus()
    window.show_page(page)
    QTest.qWait(50)
    assert 0 < len(set(asked)) <= len(CATALOG.heroes) and page.picker.search.hasFocus()
    window.tabs.tabBar().setFocus()
    QTest.keyClick(window.tabs.tabBar(), Qt.Key.Key_Right)
    QTest.keyClick(window.tabs.tabBar(), Qt.Key.Key_Left)
    assert window.shown_page() is page and window.tabs.tabBar().hasFocus()


def test_a_defence_is_suggested_and_kept_only_when_it_is_taken(start):
    window = start()
    page = window.arena_page
    page._show_home(True)
    assert page._own_defence == (None,) * 4 and not page.suggest_button.isHidden()
    page.suggest_button.click()
    assert page.title.text() == "Defend with these four" and page.suggest_button.isHidden()
    assert "not by results" in page.sentence.text()
    first = [point.hero for _, point in page._drafts[0].places]
    page.more_button.click()
    second = [point.hero for _, point in page._drafts[page._draft].places]
    assert first != second
    page._tapped(0)  # nothing to change before it is taken
    assert page.asking is None
    page.home_back.click()  # back to the own team, which is still the empty one
    assert page.at_home and page.title.text() == "My Defense Team"
    assert page._store.defence(window.current_profile_id()) == (None,) * 4
    page.suggest_button.click()
    page.take_button.click()
    assert list(page._store.defence(window.current_profile_id())) == first
    assert page.title.text() == "My Defense Team" and page.take_button.isHidden()
    page.home_back.click()
    assert not page.at_home


def test_no_defence_is_suggested_with_fewer_than_four_ready(start):
    page = start(ready=range(11, 14)).arena_page
    page._show_home(True)
    assert page.suggest_button.isHidden() and "four Ready heroes" in page.sentence.text()


# The defenders at their places (owner, on 0.12.0)


def tap(page, number):
    """In the list, as with the mouse."""
    tiles = page.picker.tiles
    tiles.tapped.emit(next(tiles.item(row) for row in range(tiles.count())
                           if tiles.item(row).data(Qt.ItemDataRole.UserRole) == sid(number)))


def test_a_hero_is_tapped_then_its_place(start):
    page = start().arena_page
    tap(page, 5)
    assert page.fight.defence == () and page.title.text() == "Where does Sample Hero 05 stand?"
    assert page.defence_view.seats[3].accessibleName() == "Back: empty. Put Sample Hero 05 here"
    tap(page, 5)  # a second tap puts it back
    assert page.hand == "" and page.title.text() == "Who defends?"
    tap(page, 5)
    tap(page, 6)  # or another one instead
    page.defence_view.seats[3].click()
    assert page.fight.places == (None, None, None, sid(6)) and page.hand == ""
    tap(page, 7)
    page.defence_view.seats[3].click()  # a filled place: the new one stands there
    assert page.fight.places == (None, None, None, sid(7))
    page.undo_button.click()
    assert page.fight.places == (None, None, None, sid(6))


def test_a_placed_hero_is_moved_exchanged_and_put_back(start):
    page = start().arena_page
    enter(page, 1, 2)
    seats = page.defence_view.seats
    seats[0].click()
    assert page.hand == sid(1) and "in your hand" in seats[0].accessibleName()
    assert "Change places with Sample Hero 01" in seats[1].accessibleName()
    seats[0].click()
    assert page.hand == "" and page.fight.places == (sid(1), sid(2), None, None)
    seats[0].click()
    seats[1].click()
    assert page.fight.places == (sid(2), sid(1), None, None)
    seats[1].click()
    seats[3].click()
    assert page.fight.places == (sid(2), None, None, sid(1))
    seats[3].click()
    page.undo_button.click()  # only puts it back
    assert page.hand == "" and page.fight.places == (sid(2), None, None, sid(1))
    page.undo_button.click()
    assert page.fight.places == (sid(2), sid(1), None, None)


def test_whoever_is_typed_goes_to_the_next_free_place(start):
    page = start().arena_page
    page.defence_view.seats[1].click()  # or to the one that was tapped first
    assert page.picker.title.text() == "Who stands at the place Top?"
    enter(page, 2)
    enter(page, 1, 3, 4)
    assert page.fight.places == (sid(1), sid(2), sid(3), sid(4)) and page.picker.isHidden()


def test_places_by_keyboard_alone(start):
    page = start().arena_page
    page.picker.search.setFocus()
    QTest.keyClick(page.picker.search, Qt.Key.Key_Down)
    assert page.picker.tiles.hasFocus()
    QTest.keyClick(page.picker.tiles, Qt.Key.Key_Return)
    seats = page.defence_view.seats
    assert page.hand and seats[0].hasFocus()
    QTest.keyClick(seats[0], Qt.Key.Key_Right)
    QTest.keyClick(seats[1] if seats[1].hasFocus() else seats[2], Qt.Key.Key_Right)
    assert seats[3].hasFocus()
    held = page.hand
    QTest.keyClick(seats[3], Qt.Key.Key_Return)
    assert page.fight.places == (None, None, None, held) and page.picker.search.hasFocus()
    seats[3].setFocus()
    QTest.keyClick(seats[3], Qt.Key.Key_Space)
    assert page.hand == held and seats[3].hasFocus()  # ready for the arrow keys
    QTest.keyClick(seats[3], Qt.Key.Key_Escape)
    assert page.hand == ""
    seats[0].setFocus()
    QTest.keyClick(seats[0], Qt.Key.Key_S)
    assert page.picker.search.hasFocus() and page.picker.search.text().casefold() == "s"


def test_a_kept_defence_is_not_moved(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    page.won_button.click()
    assert not any(seat.isEnabled() for seat in page.defence_view.seats)


def test_the_same_four_at_other_places_are_the_same_defence_and_stand_as_last_time(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    page.defence_view.seats[0].click()
    page.defence_view.seats[3].click()
    stood = page.fight.places
    assert stood == (sid(4), sid(2), sid(3), sid(1))
    page.advice
    page.won_button.click()
    page.next_button.click()
    enter(page, 2, 1, 4, 3)
    assert page.fight.places == stood and "stand as last time" in page.sentence.text()
    assert [(one.won, one.lost) for one in page._records] == [(1, 0)]
    page.next_defence()
    tap(page, 1)
    page.defence_view.seats[1].click()  # placed by hand now, so nothing is moved
    enter(page, 2, 3, 4)
    assert page.fight.places == (sid(2), sid(1), sid(3), sid(4))
    assert "last time" not in page.sentence.text() and page._records


def test_damaged_places_are_no_reason_to_fail(start):
    page = start().arena_page
    for text in ("no json", "[]", '{"a": 1}'):
        page._settings.set(f"arena_places:{page._profile_id}", text)
        page.next_defence()
        enter(page, *DEFENCE)
        assert page.fight.places == tuple(sid(n) for n in DEFENCE)


def test_it_says_that_the_team_is_for_auto_and_who_is_hit_first(start):
    page = start().arena_page
    enter(page, *DEFENCE)
    assert page.sentence.text().startswith("The Arena is fought on Auto, so this team is chosen")
    assert "They probably hit Sample Hero" in said(page)
    assert "Your first target: Your team probably hits Sample Hero" in said(page)
    assert "Leave alone" not in said(page)


def test_no_part_is_ever_a_window_of_its_own(start):
    """One that was shown before it had its place took the keys away from the main window."""
    window = start()
    shown = []
    watch = type("Watch", (QObject,), {"eventFilter": lambda self, one, event: bool(
        event.type() == QEvent.Type.Show and one.isWidgetType() and one.isWindow()
        and shown.append(type(one).__name__))})()
    QApplication.instance().installEventFilter(watch)
    try:
        window.use_catalog(CATALOG)
        enter(window.arena_page, *DEFENCE)
    finally:
        QApplication.instance().removeEventFilter(watch)
    assert shown == []
