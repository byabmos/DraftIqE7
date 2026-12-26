"""The draft screen, used as a player would: mostly from the keyboard."""

import json
import sqlite3
import zipfile
from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from draftiqe7.db.database import open_database
from draftiqe7.draft.rules import current_rules, load_rules
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness
from draftiqe7.ui.about_section import rules_words
from draftiqe7.ui.report_drafts import cases
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero
from illegal_drafts import ALL, HEROES, steps

MINE, THEIRS = Side.MINE, Side.THEIRS
CATALOG = parse_catalog(
    dataset(*(hero(n, name=f"Sample Hero {n:02}") for n in range(1, 31))), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(catalog=CATALOG):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path)
        window.show_page(window.draft_page)
        window.show()
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


@pytest.fixture
def page(start):
    return start().draft_page


@pytest.fixture
def answers(monkeypatch):
    """Answer every question the same way and remember what was asked."""
    asked = []

    def set_answer(button):
        def reply(*args, **kwargs):
            asked.append(args[2])
            return button
        monkeypatch.setattr(QMessageBox, "question", reply)
        return asked
    return set_answer


def name(number):
    return f"sample:{number}"


def type_heroes(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.search, f"{number:02}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)


def step(page):
    return page.step.text(), page.where.text()


def test_whole_draft_from_the_keyboard(page):
    assert step(page) == ("Pre-bans", "Your pre-ban")
    type_heroes(page, 1, 2, 3, 4)
    assert step(page) == ("Your turn: 1 pick", "Your pick 1")
    type_heroes(page, 5)
    assert step(page) == ("Opponent's turn: 2 picks", "Opponent's pick 1")
    type_heroes(page, 6, 7, 8, 9, 10, 11, 12, 13, 14)
    assert step(page) == ("Bans", "Your ban")
    type_heroes(page, 6, 5)
    assert page.step.text() == "Draft finished"
    assert page.draft.picks(MINE) == tuple(map(name, (5, 8, 9, 12, 13)))
    assert page.draft.lineup(THEIRS) == tuple(map(name, (7, 10, 11, 14)))
    assert page.message.isHidden() and page.result_row.isVisible()
    assert page.slots[Kind.PICK, THEIRS, 0].remark == "Banned"
    assert page.slots[Kind.PICK, MINE, 2].remark == "Ban Protection"


def test_opponent_first(page):
    page.first[THEIRS].click()
    type_heroes(page, 1, 2, 3, 4)
    assert step(page) == ("Opponent's turn: 1 pick", "Opponent's pick 1")


def test_wrong_first_pick_noticed_late(page):
    type_heroes(page, 1, 2, 3, 4, 5, 6)
    page.first[THEIRS].click()
    assert page.draft.picks(THEIRS) == (name(5),) and page.draft.picks(MINE) == (name(6),)
    assert page.message.isHidden() and page.where.text() == "Your pick 2"


def test_mouse_enters_once_and_returns_to_the_search_field(page):
    rect = page.grid.visualRect(page.model.index(0))
    QTest.mouseClick(page.grid.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert len(page.draft.actions) == 1
    assert page.window().focusWidget() is page.search


def test_arrow_keys_choose_another_hero(page):
    QTest.keyClicks(page.search, "hero 1")
    QTest.keyClick(page.search, Qt.Key.Key_Right)
    chosen = page.model.items[1].hero.id
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.actions[0].hero == chosen


def test_undo_and_redo_by_key_and_button(page):
    type_heroes(page, 1, 2)
    QTest.keyClick(page.search, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(page.draft.actions) == 1
    page.undo_button.click()
    assert not page.draft.actions and not page.undo_button.isEnabled()
    page.redo()
    page.redo()
    assert len(page.draft.actions) == 2 and not page.draft.undone


def test_clicking_a_place_corrects_it(page):
    type_heroes(page, 1, 2, 3, 4, 5, 6)
    page.slots[Kind.PICK, MINE, 0].click()
    assert page.where.text() == "Change your pick: Sample Hero 05"
    assert page.slots[Kind.PICK, MINE, 0].isChecked()
    type_heroes(page, 20)
    assert page.draft.picks(MINE) == (name(20),)
    assert page.where.text() == "Opponent's pick 2"  # back to where the draft was


def test_escape_leaves_a_correction(page):
    type_heroes(page, 1, 2, 3, 4, 5)
    page.slots[Kind.PICK, MINE, 0].click()
    QTest.keyClicks(page.search, "x")
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert page.search.text() == "" and page.where.text().startswith("Change")
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert page.where.text() == "Opponent's pick 1"


def test_pre_ban_that_never_happened_can_be_removed_or_skipped(page):
    type_heroes(page, 1, 2)
    page.slots[Kind.PRE_BAN, MINE, 1].click()
    page.remove_button.click()
    assert page.draft.chosen(Kind.PRE_BAN, MINE) == (name(1),)
    page.skip_button.click()
    type_heroes(page, 5)
    assert page.where.text() == "Opponent's pick 1"
    assert page.skip_button.isHidden()


def test_step_against_an_unconfirmed_rule_is_entered_and_marked(page):
    page.draft = Draft(load_rules()["2026-12-23.2"], MINE)  # begun before any was confirmed
    page.refresh()
    assert "marked, not refused" in rules_words(page.draft.rules)
    type_heroes(page, 1, 2, 3, 4, 1)
    assert page.draft.picks(MINE) == (name(1),)
    assert "Hero 01: That hero was pre-banned." in page.message.text()
    page.slots[Kind.PICK, MINE, 0].click()
    type_heroes(page, 9)
    assert page.message.isHidden()


def refused(page, hero_id):
    """Neither typing nor any other way enters this hero. Gives the reason."""
    before = page.draft
    page.search.setText(page._name(hero_id))
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert not page.enter(hero_id) and page.draft == before
    page.search.clear()
    page.enter(hero_id)
    return page.message.text()


def test_confirmed_rules_refuse_and_the_others_still_mark(page):
    assert "a step against them is refused" in rules_words(page.draft.rules)
    type_heroes(page, 1, 2, 3, 4)
    assert refused(page, name(1)) == "That hero was pre-banned."
    type_heroes(page, 5)
    assert refused(page, name(5)) == "The other side has picked that hero."
    page.draft = replace(page.draft, rules=load_rules()["2026-12-24"])  # official only, then
    page.refresh()
    assert "is refused; against the others it is only marked" in rules_words(page.draft.rules)
    type_heroes(page, 5)
    assert page.draft.picks(THEIRS) == (name(5),)
    assert "official but not checked" in page.message.text()


@pytest.mark.parametrize("number", ALL)
def test_the_ten_illegal_drafts_under_the_confirmed_rules(start, number):
    """Every one of the illegal steps is refused, with the reason."""
    page = start(parse_catalog(dataset(*(
        hero(n, name=f"Sample Hero {n:02}") for n in range(1, HEROES + 1))),
        approved=frozenset())).draft_page
    first, actions = steps(number)
    loose = Draft(load_rules()["2026-12-23"], first)
    for action in actions:
        broken = [problem.message.split(".")[0] for problem in loose.check(action)]
        page.draft = Draft.from_dict(
            {**loose.to_dict(), "rules": current_rules().version}, load_rules())
        page.refresh()
        if broken:
            assert broken[0] in refused(page, action.hero)
        else:
            assert page.enter(action.hero)
        loose = loose.add(action)


def test_impossible_step_is_refused_with_a_reason(page):
    type_heroes(page, 1, 2, 3, 4, 5)
    before = page.draft
    assert not page.enter(name(5)) or page.draft.problems()  # the opponent names my hero
    page.draft = before
    page.slots[Kind.PRE_BAN, MINE, 0].click()
    assert not page.enter(name(2))
    assert "already" in page.message.text() and page.draft == before


def test_no_match_says_so_and_enters_nothing(page):
    QTest.keyClicks(page.search, "zzz")
    assert "zzz" in page.empty.accessibleName() and page.empty.isVisible()
    assert page.grid.isHidden()
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert not page.draft.actions
    page.search.clear()
    assert page.empty.isHidden() and page.grid.isVisible()


def test_league_sets_the_places_and_is_remembered(page, answers):
    answers(QMessageBox.StandardButton.Yes)
    page.league.setCurrentIndex(page.league.findData("gold"))
    assert page.draft.league == "gold"
    type_heroes(page, 1, 2, 3, 4, 5)
    page.end_draft()
    assert page.draft.league == "gold" and not page.draft.actions


def test_draft_survives_a_restart_and_stays_with_its_profile(start):
    window = start()
    type_heroes(window.draft_page, 1, 2, 3, 4, 5)
    first = window.current_profile_id()
    window.create_profile("Other")
    assert not window.draft_page.draft.actions
    type_heroes(window.draft_page, 9)
    window._reload_profiles(first)
    assert len(window.draft_page.draft.actions) == 5
    window.close()
    again = start().draft_page
    assert again.draft.picks(MINE) == (name(5),)


def test_draft_from_before_a_rules_change_goes_on_under_its_own_rules(start, answers):
    answers(QMessageBox.StandardButton.Yes)
    window = start()
    old = Draft(load_rules()["2026-12-23"], MINE, "gold")
    window.draft_page._drafts.keep(window.current_profile_id(), json.dumps(old.to_dict()))
    window.close()
    page = start().draft_page
    assert page.draft == old and "2026-12-23." in rules_words(page.draft.rules)
    type_heroes(page, *range(1, 8))
    assert page.draft.rules.version == "2026-12-23"
    assert json.loads(page._drafts.running(page._profile_id).record)["rules"] == "2026-12-23"
    page.end_draft()
    assert page.draft.rules.version == current_rules().version
    (entry,) = page._drafts.history(page._profile_id)
    kept = Draft.from_dict(json.loads(entry.record), load_rules())
    assert kept.rules.version == "2026-12-23" and len(kept.actions) == 7
    assert len(page.history_dialog().entries) == 1


def test_ending_an_unfinished_draft_asks_first(page, answers):
    asked = answers(QMessageBox.StandardButton.No)
    type_heroes(page, 1)
    page.end_draft()
    assert len(asked) == 1 and len(page.draft.actions) == 1
    answers(QMessageBox.StandardButton.Yes)
    page.end_draft()
    assert not page.draft.actions and len(page.history_dialog().entries) == 1


def test_result_and_note_reach_the_history(page, answers):
    type_heroes(page, *range(1, 15), 6, 5)
    page.results["won"].click()
    page.note.setText("private words")
    page.end_draft()
    assert not any(button.isChecked() for button in page.results.values())
    history = page.history_dialog()
    (entry,) = history.entries
    assert (entry.result, entry.note) == ("won", "private words")
    assert "Hero 05 (banned)" in history.table.item(0, 3).text()
    result, note = history.controls[entry.id]
    result.setCurrentIndex(result.findData("lost"))
    note.setText("changed")
    note.editingFinished.emit()
    entry = page.history_dialog().entries[0]
    assert (entry.result, entry.note) == ("lost", "changed")
    asked = answers(QMessageBox.StandardButton.No)
    history.table.selectRow(0)
    history.delete_button.click()
    assert asked and history.entries
    answers(QMessageBox.StandardButton.Yes)
    history.delete_button.click()
    assert not history.entries and not history.delete_all_button.isEnabled()


def test_learning_is_off_until_switched_on(page):
    dialog = page.history_dialog()
    assert not dialog.consent.isChecked()
    dialog.consent.click()
    assert page.history_dialog().consent.isChecked()


def test_failure_to_store_the_end_keeps_the_draft(page, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args))
    type_heroes(page, *range(1, 15), 6, 5)
    monkeypatch.setattr(page._drafts, "end", lambda _: (_ for _ in ()).throw(
        sqlite3.OperationalError("locked")))
    page.end_draft()
    assert warned and len(page.draft.actions) == 16


def test_damaged_draft_is_put_aside_and_the_app_still_starts(start):
    window = start()
    profile = window.current_profile_id()
    window.draft_page._drafts.keep(profile, "{broken")
    window.close()
    page = start().draft_page
    assert not page.draft.actions
    history = page.history_dialog()
    assert "cannot be read" in history.table.item(0, 3).text()
    assert not cases(page)  # and it does not stand in the way of a report


def test_roster_changes_reach_the_list_at_once(start):
    window = start()
    page = window.draft_page
    page.skip_button.click()
    assert {c.remark for c in page.model.items} == {"Not owned"}
    combo = window.roster_page.readiness[name(20)]
    combo.setCurrentIndex(combo.findData(Readiness.READY.value))
    assert (page.model.items[0].hero.id, page.model.items[0].remark) == (name(20), "")


def test_hero_missing_from_newer_data_is_still_shown(start):
    window = start()
    type_heroes(window.draft_page, 30)
    window.close()
    fewer = parse_catalog(dataset(hero(1)), approved=frozenset())
    page = start(fewer).draft_page
    assert page.slots[Kind.PRE_BAN, MINE, 0].name == "Sample Hero 30"  # kept with the draft


def test_without_hero_data_the_screen_opens(start):
    empty = parse_catalog(dataset(hero(1)), approved=frozenset())
    object.__setattr__(empty, "heroes", ())
    page = start(empty).draft_page
    assert page.model.rowCount() == 0
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert not page.draft.actions


def test_the_app_opens_on_home_and_leads_on_without_heroes(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, CATALOG, tmp_path)
    window.show()
    window.data_notice.hide()  # about sample data, which no player sees
    window.home.refresh()
    assert window.shown_page() is window.home and window.home.reminder.what == "heroes"
    window.home.reminder.buttons.itemAt(1).widget().click()
    assert window.shown_page() is window.heroes_page
    window._repo.set_readiness(window.current_profile_id(), name(1), Readiness.READY)
    again = MainWindow(connection, CATALOG, tmp_path)
    again.show()
    assert again.shown_page() is again.home and not again.home.reminder.what
    for one in (window, again):
        one.deleteLater()
    connection.close()


def test_report_holds_the_draft_but_no_note_or_profile_name(start, tmp_path):
    window = start()
    window.create_profile("Secret Squad")
    page = window.draft_page
    type_heroes(page, *range(1, 15), 6, 5)
    page.note.setText("planted secret")
    page.note.editingFinished.emit()
    dialog = window.report_dialog()
    dialog.next_button.click()
    for _ in range(300):
        QTest.qWait(20)
        if dialog.pages.currentIndex():
            break
    assert "Hero 05" in dialog.previews["draft.txt"].toPlainText()
    assert dialog.save_to(tmp_path / "report.zip")
    with zipfile.ZipFile(tmp_path / "report.zip") as archive:
        everything = b"".join(archive.read(n) for n in archive.namelist()).decode("utf-8")
        assert '"sample:14"' in archive.read("draft.txt").decode("utf-8")
    assert "planted" not in everything and "Secret Squad" not in everything
    picture = window.screenshot().toImage()
    corner = page.note.mapTo(window, QPoint(3, 3)) * picture.devicePixelRatio()
    assert picture.pixelColor(corner) == QColor("#808080")
    page.end_draft()
    assert "Hero 05" in cases(page)[0].write(lambda: False)  # once it has ended


def test_window_fits_a_low_screen(start):
    window = start()
    assert window.minimumSizeHint().height() <= 640


def test_pressing_enter_twice_enters_one_hero(page):
    type_heroes(page, 1)
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert len(page.draft.actions) == 1
    QTest.keyClick(page.search, Qt.Key.Key_Down)  # choosing without typing still works
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert len(page.draft.actions) == 2


def test_note_being_typed_survives_closing_the_window(start):
    window = start()
    type_heroes(window.draft_page, *range(1, 15), 6, 5)
    window.draft_page.note.setFocus()
    QTest.keyClicks(window.draft_page.note, "too slow")
    window.close()
    assert start().draft_page.note.text() == "too slow"


def test_a_finished_draft_is_not_lost_when_every_step_is_taken_back(page):
    """The owner's match of 2026-12-26, 15:14: gone from My drafts after Undo to the start."""
    said = []
    page.kept.connect(said.append)
    type_heroes(page, *range(1, 15), 6, 5)
    page.results["won"].click()
    page.note.setText("close")
    page.note.editingFinished.emit()
    while page.draft.actions:
        page.undo()
    (kept,) = page.history_dialog().entries
    assert (kept.result, kept.note) == ("won", "close")
    assert len(json.loads(kept.record)["actions"]) == 16
    assert said == ["The finished draft stays in My drafts"]
    type_heroes(page, 21, 22)  # the next match is another draft
    assert len(page.history_dialog().entries) == 1
    assert page.token not in kept.record


def test_a_finished_draft_with_steps_taken_back_is_ended_whole(page, answers):
    type_heroes(page, *range(1, 15), 6, 5)
    for _ in range(6):
        page.undo()
    page.end_draft()  # nothing to ask: it had been finished
    (kept,) = page.history_dialog().entries
    assert len(json.loads(kept.record)["actions"]) == 16 and not page.draft.actions


def test_a_finished_draft_survives_a_restart_and_then_undo(start):
    window = start()
    type_heroes(window.draft_page, *range(1, 15), 6, 5)
    window.close()
    page = start().draft_page
    while page.draft.actions:
        page.undo()
    assert len(page.history_dialog().entries) == 1


def test_a_corrected_ban_and_an_unfinished_draft_leave_nothing_behind(page):
    type_heroes(page, *range(1, 15), 6, 5)
    page.undo()
    type_heroes(page, 8)  # another ban than first entered: a correction
    assert page.draft.finished and not page.history_dialog().entries
    page.end_draft()
    assert len(page.history_dialog().entries) == 1
    type_heroes(page, 1, 2, 3, 4, 5)
    while page.draft.actions:
        page.undo()
    assert len(page.history_dialog().entries) == 1


def test_undoing_everything_clears_the_result(page):
    type_heroes(page, *range(1, 15), 6, 5)
    page.results["won"].click()
    while page.draft.actions:
        page.undo()
    assert not any(button.isChecked() for button in page.results.values())
