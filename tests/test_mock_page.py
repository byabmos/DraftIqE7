"""Mock Battle in the window: from the Battle Rules to the last round. Invented heroes only."""

from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QWidget

from draftiqe7.db.database import open_database
from draftiqe7.draft.choices import next_target
from draftiqe7.draft.mock_battle import LINES, NAMES, BattleRules
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero

R = BattleRules
CLASSES = ["Sample Guard", "Sample Caster"]
CATALOG = parse_catalog(dataset(*(
    hero(n, name=f"Sample Hero {n:02}", hero_class=CLASSES[n % 2]) for n in range(1, 71))),
    approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(size=(1366, 768)):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, CATALOG, tmp_path)
        window.resize(*size)
        window.show()
        QTest.qWait(20)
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


def begin(window, battle_rules, **options):
    page = window.mock_page
    window.tabs.setCurrentWidget(page)
    page.cards[battle_rules].box.click()
    for name, value in options.items():
        page.rows[name].buttons[value].click()
    page.next_button.click()
    return page


def draft(window, result, end=True):
    """Every step of the round on the Draft page, as the rules ask for it."""
    page = window.draft_page
    free = iter([h for h in page._heroes if h not in page.draft.barred()])
    while target := next_target(page.draft):
        picks = page.draft.picks(target.side.other)
        assert page.enter(picks[0] if target.kind is Kind.FINAL_BAN else next(free))
    assert page.draft.problems() == []
    page._set_result(result)
    if end:
        page.end_draft()
        QTest.qWait(5)


def test_the_battle_rules_have_the_games_names_and_a_line_each(start):
    page = start().mock_page
    assert [card.box.text() for card in page.cards.values()] == [
        "Standard", "Round Mode", "Lunatic Draft", "Draft Mode", "No Duplicate Classes"]
    assert NAMES.keys() == LINES.keys() == page.cards.keys()
    assert page.cards[R.STANDARD].box.isChecked() and page.next_button.text() == "Start the draft"
    QTest.mouseClick(page.cards[R.ROUND_MODE], Qt.MouseButton.LeftButton)
    assert page.room.battle_rules is R.ROUND_MODE and page.next_button.text() == "Start Round 1"
    assert list(page.rows) == ["best_of", "pre_bans", "ban_protection", "warfare"]
    assert page.rows["best_of"].buttons[3].text() == "✓ Best of 3"


def test_options_are_remembered_and_saved_under_a_name(start):
    page = start().mock_page
    page.cards[R.LUNATIC_DRAFT].box.click()
    page.rows["added"].buttons[1].click()
    page.friend.setText(" Sam ")
    page.friend.editingFinished.emit()
    page.save_name.setText("Friday with the guys")
    page.save_button.click()
    chosen = page.room
    assert (chosen.added, chosen.friend) == (1, "Sam")
    page.cards[R.STANDARD].box.click()
    assert page.room.friend == "Sam"  # no part of the Battle Rules, so it stays
    start.stop()

    page = start().mock_page
    assert page.room.battle_rules is R.STANDARD and list(page.kept.saved) == [
        "Friday with the guys"]
    page._saved.itemAt(0).widget().layout().itemAt(0).widget().click()
    assert page.room == chosen and page.rows["added"].buttons[1].isChecked()
    page.forget_button.click()
    assert not page.kept.saved and page.saved_row.isHidden()


def test_a_best_of_three_in_round_mode(start):
    window = start()
    page = begin(window, R.ROUND_MODE)
    on_draft = window.draft_page
    assert window.tabs.currentWidget() is on_draft
    assert on_draft.draft.mock.number == 1 and on_draft.draft.turn().left == 4
    draft(window, "lost")
    assert window.tabs.currentWidget() is page  # it comes back by itself
    assert page.title.text() == "Round 2 comes next" and page.score.text() == "You 0 : 1 Opponent"
    assert page.first_hint.text().startswith("You lost Round 1, so you choose.")
    assert page.gone.isVisible() and len(page.standing.next.earlier_pre_bans) == 4
    page.firsts[Side.THEIRS].click()
    page.next_button.click()
    assert on_draft.draft.first is Side.THEIRS and not on_draft.first_pick_open
    assert on_draft.draft.turn().left == 2 and len(on_draft.draft.barred()) == 4
    draft(window, "won")
    assert page.first_hint.text().startswith("Opponent lost Round 2 and chooses.")
    page.next_button.click()
    assert not on_draft._first_known  # nobody said it, so the draft asks
    draft(window, "won")
    assert page.title.text() == "You won the Mock Battle"
    assert page.score.text() == "You 2 : 1 Opponent" and page.next_button.text() == "Play again"
    assert page.options_button.isHidden()
    page.next_button.click()
    assert on_draft.draft.mock.number == 1 and on_draft.draft.barred() == {}


def test_a_best_of_three_in_lunatic_draft_over_restarts(start):
    window = start()
    begin(window, R.LUNATIC_DRAFT)
    start.stop()
    window = start()  # before the first step
    assert window.draft_page.draft.mock.number == 1
    draft(window, "won", end=False)
    start.stop()
    window = start()  # before it was ended
    assert window.draft_page.draft.finished and window.mock_page.running.number == 1
    picked = {h for side in Side for h in window.draft_page.draft.picks(side)}
    window.draft_page.end_draft()
    QTest.qWait(5)
    start.stop()
    window = start()  # between the rounds
    page = window.mock_page
    window.tabs.setCurrentWidget(page)
    assert page.score.text() == "You 1 : 0 Opponent"
    assert set(page.standing.next.lunatic_ban_list) == picked and len(picked) == 10
    assert page.first_hint.text().startswith("The game shows it.")
    page.next_button.click()
    assert len(window.draft_page.draft.barred()) == 14
    draft(window, "lost")
    assert not picked & page.standing.next.lunatic_ban_list.keys()  # free again
    draft_count = len(page._drafts.history(page._profile_id))
    page.next_button.click()
    draft(window, "won")
    assert page.score.text() == "You 2 : 1 Opponent"
    assert len(page._drafts.history(page._profile_id)) == draft_count + 1 == 3


def test_no_duplicate_classes_knows_the_classes_also_after_a_restart(start):
    window = start()
    begin(window, R.NO_DUPLICATE_CLASSES)
    window.draft_page.enter("sample:1")
    start.stop()
    on_draft = start().draft_page
    assert on_draft.draft.legal(Kind.PICK, Side.THEIRS, ["sample:3"]) == ["sample:3"]
    on_draft.enter("sample:3")
    on_draft.enter("sample:4")
    assert on_draft.draft.legal(Kind.PICK, Side.MINE, ["sample:5", "sample:6"]) == ["sample:6"]


def test_who_won_can_be_said_later_and_a_round_played_again(start):
    window = start()
    page = begin(window, R.ROUND_MODE)
    draft(window, None)
    assert not page.next_button.isEnabled() and page.why_not.text() == "First say who won."
    page.results["lost"].click()
    assert page.next_button.isEnabled() and page.score.text() == "You 0 : 1 Opponent"
    page.again_button.click()
    assert window.draft_page.draft.mock.number == 1
    draft(window, "won")
    assert page.score.text() == "You 1 : 0 Opponent" and page.standing.next.number == 2


def test_options_are_corrected_in_the_middle_of_a_round(start):
    window = start()
    page = begin(window, R.LUNATIC_DRAFT)
    on_draft = window.draft_page
    on_draft.enter("sample:1")
    window.tabs.setCurrentWidget(page)
    page.options_button.click()
    assert [rules for rules, card in page.cards.items() if card.isVisible()] == [R.LUNATIC_DRAFT]
    page.rows["pre_bans"].buttons[1].click()
    page.rows["ban_protection"].buttons[False].click()
    page.next_button.click()
    assert on_draft.draft.chosen(Kind.PRE_BAN, Side.MINE) == ("sample:1",)
    assert on_draft.draft.turn().left == 1 and page.kept.open[1].pre_bans == 1
    page.options_button.click()
    page.rows["pre_bans"].buttons[2].click()
    page.leave_button.click()  # back, without a change
    assert page.kept.open[1].pre_bans == 1 and not page.correcting


def test_an_open_draft_is_never_replaced(start):
    window = start()
    window.draft_page.enter("sample:1")
    before = window.draft_page.draft
    page = window.mock_page
    window.tabs.setCurrentWidget(page)
    assert not page.next_button.isEnabled() and "End it first" in page.why_not.text()
    page.next_button.click()
    assert window.draft_page.draft is before and page.kept.open is None


def test_a_round_can_wait_for_a_ranked_draft(start):
    window = start()
    page = begin(window, R.ROUND_MODE)
    draft(window, "won")
    page.next_button.click()
    window.tabs.setCurrentWidget(page)
    assert page.again_button.text() == "Not now"
    page.again_button.click()
    assert window.draft_page.draft.mock is None
    window.tabs.setCurrentWidget(window.draft_page)
    draft(window, "lost")  # an ordinary one
    assert window.tabs.currentWidget() is window.draft_page  # it was no round, so nothing moved
    window.tabs.setCurrentWidget(page)
    assert page.score.text() == "You 1 : 0 Opponent"
    start.stop()
    assert start().draft_page.draft.mock is None


def test_a_match_with_rounds_is_ended_only_after_a_question(start, monkeypatch):
    window = start()
    page = begin(window, R.ROUND_MODE)
    draft(window, "won")
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answers.pop(0))
    page.leave_button.click()
    assert page.kept.open is not None
    page.leave_button.click()
    assert page.kept.open is None and page.title.text() == "Battle Rules"
    assert len(page._drafts.history(page._profile_id)) == 1


def test_new_hero_data_keeps_a_round_that_was_begun(start):
    window = start()
    begin(window, R.LUNATIC_DRAFT)
    window.use_catalog(CATALOG)
    assert window.draft_page.draft.mock.number == 1 and window.draft_page.draft.classes


def test_draft_mode_from_three_heroes_to_the_result(start):
    window = start()
    page = begin(window, R.DRAFT_MODE)
    view = page.draft_mode
    assert window.tabs.currentWidget() is page and page.pages.currentWidget() is view
    number = 0
    for _ in range(5):
        for _ in range(3):
            number += 1
            view.search.setText(f"Hero {number:02}")
            view._enter_first()
        assert len(view.cards) == 3 and view.search.isHidden()
        card = view.cards[f"sample:{number}"]
        assert card.lines[0] == "No statistics on this hero."
        card.take.click()
    assert window.draft_page.draft.picks(Side.MINE) == tuple(
        f"sample:{n}" for n in range(3, 16, 3))
    view.search.setText("Hero 16")
    view._enter_first()
    view.undo_button.click()
    for n in range(16, 21):
        view.search.setText(f"Hero {n}")
        view._enter_first()
    assert view.title.text() == "Whom do you ban?" and len(view.cards) == 5
    view.cards["sample:17"].take.click()
    view.cards["sample:3"].take.click()
    assert window.draft_page.draft.finished and window.draft_page.draft.problems() == []
    view.results["won"].click()
    QTest.qWait(5)
    assert page.title.text() == "You won the Mock Battle"


def test_nobody_is_called_best_without_evidence(start):
    window = start()
    view = begin(window, R.DRAFT_MODE).draft_mode
    for n in (1, 2, 3):
        view.search.setText(f"Hero {n:02}")
        view._enter_first()
    assert all(card.take.objectName() == "" for card in view.cards.values())


@pytest.mark.parametrize("size", [(640, 1040), (1000, 640), (1366, 768), (1080, 1880)])
@pytest.mark.parametrize("battle_rules", [R.LUNATIC_DRAFT, R.DRAFT_MODE])
def test_nothing_is_wider_than_the_window(start, size, battle_rules):
    window = start(size)
    page = window.mock_page
    page.room = replace(page.room, friend="A friend with a very long name indeed")
    begin(window, battle_rules)
    if battle_rules is R.LUNATIC_DRAFT:
        draft(window, "won")
    else:
        for n in (1, 2, 3):
            page.draft_mode.search.setText(f"Hero {n:02}")
            page.draft_mode._enter_first()
    QTest.qWait(20)
    assert (window.width(), window.height()) == size
    for part in page.findChildren(QWidget):
        if part.isVisible():
            left = part.mapTo(page, QPoint(0, 0)).x()
            assert left >= 0 and left + part.width() <= page.width(), part
