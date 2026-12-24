"""Every slip in a live draft can be put right, also where the rules refuse.

These are the faults the independent review of 2026-12-24 found. The keys go to the
control that really has the focus, as they do for a player.
"""

import itertools
import json
import sqlite3

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.draft.rules import FIRST, current_rules, load_rules
from draftiqe7.draft.state import Action, Draft, DraftError, IllegalAction, Kind, Side
from draftiqe7.draft.unlisted import name_without_data, unlisted_id
from draftiqe7.models.hero import parse_catalog
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero

MINE, THEIRS = Side.MINE, Side.THEIRS
PICKS = [f"h{number}" for number in range(10)]
CATALOG = parse_catalog(
    dataset(*(hero(n, name=f"Sample Hero {n:02}") for n in range(1, 31))), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(catalog=CATALOG, size=None):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path)
        window.tabs.setCurrentWidget(window.draft_page)
        window.show()
        window.activateWindow()
        if size:
            window.resize(*size)
        QApplication.processEvents()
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


def type_heroes(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.search, f"{number:02}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)


def type_anywhere(page, text):
    """Each key goes to whatever has the focus."""
    for letter in text:
        QTest.keyClicks(page.window().focusWidget(), letter)
    QTest.keyClick(page.window().focusWidget(), Qt.Key.Key_Return)


def heroes(page):
    return [int(action.hero.split(":")[1]) for action in page.draft.actions]


def click(button):
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def drafted(first, picks, count, rules=None):
    draft = Draft(rules or current_rules(), first, "master")
    for side, hero_id in ((MINE, "a"), (MINE, "b"), (THEIRS, "c"), (THEIRS, "d")):
        draft = draft.add(Action(Kind.PRE_BAN, side, hero_id))
    for hero_id, who in list(zip(picks, draft.rules.order))[:count]:
        draft = draft.add(Action(Kind.PICK, first if who == FIRST else first.other, hero_id))
    return draft


# The record

@pytest.mark.parametrize("first", list(Side))
def test_any_two_picks_entered_the_wrong_way_round_can_be_swapped(first):
    for count in range(2, 11):
        for one, two in itertools.combinations(range(count), 2):
            mixed = PICKS[:]
            mixed[one], mixed[two] = mixed[two], mixed[one]
            for place in (one, two):  # from either end
                fixed = drafted(first, mixed, count).correct(4 + place, PICKS[place])
                assert fixed.actions == drafted(first, PICKS, count).actions
                assert not fixed.problems()


@pytest.mark.parametrize("first", list(Side))
def test_a_final_ban_follows_picks_swapped_across_the_sides(first):
    draft = drafted(first, PICKS, 10)
    banned = draft.picks(first.other)[0]
    draft = draft.add(Action(Kind.FINAL_BAN, first, banned))
    fixed = draft.correct(4, banned)  # the first pick and the one that was banned
    assert fixed.chosen(Kind.FINAL_BAN, first) == (PICKS[0],) == fixed.picks(first.other)[:1]
    assert not fixed.problems()


@pytest.mark.parametrize("first", list(Side))
def test_one_pick_too_many_can_be_removed_at_any_time(first):
    for place in range(10):
        for later in range(10 - place):
            wrong = [*PICKS[:place], "extra", *PICKS[place:]]
            draft = drafted(first, wrong, place + 1 + later).remove(4 + place)
            assert draft.actions == drafted(first, PICKS, place + later).actions
            assert not draft.problems()


def test_removing_a_pick_from_a_finished_draft_asks_for_the_final_bans_again():
    draft = drafted(MINE, PICKS, 10)
    draft = draft.add(Action(Kind.FINAL_BAN, MINE, draft.picks(THEIRS)[0]))
    fixed = draft.remove(4)
    assert fixed.turn().kind is Kind.PICK and not fixed.chosen(Kind.FINAL_BAN, MINE)


def test_older_rules_keep_correcting_as_they_did():
    old = drafted(MINE, PICKS, 6, load_rules()["2026-12-23"])
    assert old.correct(4, PICKS[1]).problems()  # marked, not swapped
    assert len(old.remove(4).problems()) > 0  # nobody changes sides


def test_a_pre_ban_corrected_to_a_picked_hero_says_what_to_do():
    with pytest.raises(IllegalAction, match="has been picked. Correct the pick first"):
        drafted(MINE, PICKS, 3).correct(0, PICKS[1])


def test_a_refusal_says_each_reason_once():
    problem = drafted(MINE, PICKS, 1).check(Action(Kind.PICK, MINE, "x"))[0]
    assert str(IllegalAction([problem, problem])) == problem.message


@pytest.mark.parametrize("text", ["[" * 100_000, "", "null", "{", "[1]"])
def test_a_damaged_record_is_refused_whatever_it_looks_like(text):
    with pytest.raises(DraftError):
        Draft.read(text, load_rules())


def test_names_of_heroes_without_data():
    assert unlisted_id("  New   Hero. ") == "unlisted:New Hero"
    assert unlisted_id("new hero", ["e7:c1", "unlisted:New Hero"]) == "unlisted:New Hero"
    assert unlisted_id(" . ") is None and len(unlisted_id("x" * 500)) < 80
    assert name_without_data("unlisted:New Hero") == "New Hero"
    assert name_without_data("e7:c1") == "Unknown hero (e7:c1)"


# The screen

def test_typing_after_clicking_undo_enters_the_hero(page):
    type_heroes(page, 1, 2, 3, 4, 10, 11, 12)
    click(page.undo_button)
    type_anywhere(page, "sample hero 13")
    assert heroes(page) == [1, 2, 3, 4, 10, 11, 13]


def test_typing_after_choosing_who_is_first_or_the_league_enters_the_hero(page):
    click(page.first[THEIRS])
    type_anywhere(page, "sample hero 01")
    assert heroes(page) == [1] and page.draft.first is THEIRS
    page.league.setFocus()
    page.league.setCurrentIndex(page.league.findData("master"))
    type_anywhere(page, "sample hero 02")
    assert heroes(page) == [1, 2] and page.draft.league == "master"


def test_the_buttons_still_work_with_the_keyboard(page):
    type_heroes(page, 1, 2, 3)
    page.undo_button.setFocus()
    for _ in range(2):
        QTest.keyClick(page.window().focusWidget(), Qt.Key.Key_Space)
    assert heroes(page) == [1]


def test_a_double_click_enters_one_hero(page):
    view = page.grid.viewport()
    where = page.grid.visualRect(page.model.index(3)).center()
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    for kind, held in ((QEvent.Type.MouseButtonPress, left),
                       (QEvent.Type.MouseButtonRelease, none),
                       (QEvent.Type.MouseButtonDblClick, left),
                       (QEvent.Type.MouseButtonRelease, none)):
        QApplication.sendEvent(view, QMouseEvent(
            kind, QPointF(where), QPointF(view.mapToGlobal(where)), left, held,
            Qt.KeyboardModifier.NoModifier))
    assert heroes(page) == [4]


def test_undo_takes_back_a_wrong_correction_and_redo_repeats_it(page):
    type_heroes(page, 1, 2, 3, 4, 10, 11, 12)
    page.slots[Kind.PICK, MINE, 0].click()
    type_heroes(page, 30)
    corrected = [1, 2, 3, 4, 30, 11, 12]
    assert heroes(page) == corrected
    QTest.keyClick(page.search, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert heroes(page) == [1, 2, 3, 4, 10, 11, 12]
    click(page.redo_button)
    assert heroes(page) == corrected
    type_heroes(page, 13)
    page.undo()  # the newest step first, then the correction, then the steps before it
    assert heroes(page) == corrected
    page.undo()
    page.undo()
    assert heroes(page) == [1, 2, 3, 4, 10, 11]


def test_undo_brings_back_a_removed_step(page):
    said = []
    page.kept.connect(said.append)
    type_heroes(page, 1, 2, 3, 4, 10, 30, 11, 12)
    page.slots[Kind.PICK, THEIRS, 0].click()
    page.remove_button.click()
    assert heroes(page) == [1, 2, 3, 4, 10, 11, 12] and "moved up" in said[-1]
    assert not page.draft.problems()
    page.undo()
    assert heroes(page) == [1, 2, 3, 4, 10, 30, 11, 12]


def test_swapping_picks_of_both_teams_on_the_screen(page):
    type_heroes(page, 1, 2, 3, 4, 10, 11, 13, 12, 14)
    page.slots[Kind.PICK, THEIRS, 1].click()
    type_heroes(page, 12)
    assert heroes(page) == [1, 2, 3, 4, 10, 11, 12, 13, 14]
    assert page.message.isHidden()


def test_a_pre_ban_entered_late_is_no_violation(page):
    type_heroes(page, 1, 2, 3)
    page.skip_button.click()
    type_heroes(page, 10)
    page.slots[Kind.PRE_BAN, THEIRS, 1].click()
    type_heroes(page, 4)
    assert len(page.draft.actions) == 5 and page.message.isHidden()


def test_a_hero_the_data_does_not_have(page):
    type_heroes(page, 1, 2, 3, 4, 10)
    QTest.keyClicks(page.search, "Brand New")
    assert page.unlisted_button.isVisible() and "Brand New" in page.unlisted_button.text()
    QTest.keyClick(page.search, Qt.Key.Key_Return)  # too easily a spelling mistake
    assert len(page.draft.actions) == 5
    click(page.unlisted_button)
    assert page.draft.picks(THEIRS) == ("unlisted:Brand New",)
    assert page.unlisted_button.isHidden()
    type_heroes(page, 11, 12, 13)
    QTest.keyClicks(page.search, "brand new")  # nobody can pick the hero twice
    QTest.keyClick(page.search, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert "has picked that hero" in page.message.text() and len(page.draft.actions) == 9
    page.follow_rules()
    type_heroes(page, 14, 15, 16, 17, 18)
    assert "Brand New" in [choice.hero.name for choice in page.model.items]
    QTest.keyClicks(page.search, "brand")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.chosen(Kind.FINAL_BAN, MINE) == ("unlisted:Brand New",)
    record = page.draft.to_dict()
    assert Draft.from_dict(json.loads(json.dumps(record)), load_rules()).to_dict() == record


def test_a_hero_without_data_can_be_corrected_later(page):
    type_heroes(page, 1, 2, 3, 4)
    QTest.keyClicks(page.search, "Nobody")
    click(page.unlisted_button)
    page.slots[Kind.PICK, MINE, 0].click()
    assert "Nobody" in page.where.text()
    type_heroes(page, 20)
    assert heroes(page) == [1, 2, 3, 4, 20]


def test_correcting_a_long_name_does_not_widen_the_window(start):
    long = "Sample Commander With A Remarkably Long And Unshortened Name"
    window = start(parse_catalog(dataset(hero(1, name=long), hero(2)), approved=frozenset()),
                   (1000, 640))
    page = window.draft_page
    before = window.size()
    page.enter("sample:1")
    page.slots[Kind.PRE_BAN, MINE, 0].click()
    QApplication.processEvents()
    assert window.size() == before and long in page.where.toolTip()


def test_a_draft_that_cannot_be_saved_says_so_until_it_can(page, monkeypatch):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError("disk full")
    type_heroes(page, 1)
    with monkeypatch.context() as patch:
        patch.setattr(DraftRepository, "keep", fail)
        type_heroes(page, 2, 3)
        assert "cannot be saved" in page.message.text() and heroes(page) == [1, 2, 3]
    type_heroes(page, 4)
    assert page.message.isHidden()
    stored = page._drafts.running(page._profile_id)
    assert len(json.loads(stored.record)["actions"]) == 4


# Correcting a draft after it has ended

def finish(page, *numbers):
    type_heroes(page, *numbers)
    page.results["won"].click()
    page.end_draft()


def test_an_ended_draft_can_be_opened_again_and_corrected(page):
    finish(page, 1, 2, 3, 4, *range(10, 20), 11, 10)
    before = page._drafts.history(page._profile_id)
    dialog = page.history_dialog()
    assert not dialog.reopen_button.isEnabled()
    dialog.table.selectRow(0)
    dialog.reopen_button.click()
    assert dialog.reopened
    page.show_reopened()
    page.slots[Kind.PICK, MINE, 0].click()
    type_heroes(page, 25)
    page.end_draft()
    after = page._drafts.history(page._profile_id)
    assert [(d.id, d.started, d.result) for d in after] == [
        (d.id, d.started, "won") for d in before]
    assert "sample:25" in after[0].record


def test_only_one_draft_is_open_at_a_time(page, monkeypatch):
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: said.append(args[2]))
    finish(page, 1, 2, 3, 4, *range(10, 20), 11, 10)
    type_heroes(page, 5)
    dialog = page.history_dialog()
    dialog.table.selectRow(0)
    dialog.reopen_button.click()
    assert not dialog.reopened and "still in progress" in said[0]
    assert heroes(page) == [5] and len(page._drafts.history(page._profile_id)) == 1


def test_undoing_an_opened_draft_never_deletes_it(start):
    page = start().draft_page
    finish(page, 1, 2, 3, 4, *range(10, 20), 11, 10)
    record = page._drafts.history(page._profile_id)[0].record
    page._drafts.reopen(page._profile_id, page._drafts.history(page._profile_id)[0].id)
    page.show_reopened()
    page.show_profile(page._profile_id)  # as after a restart or another profile
    while page.draft.actions:
        page.undo()
    stored = page._drafts.running(page._profile_id)
    assert stored is not None and stored.result == "won"
    assert len(json.loads(stored.record)["actions"]) >= 1 and len(record) >= len(stored.record)
