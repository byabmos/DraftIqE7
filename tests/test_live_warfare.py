"""The first step of a match in Champion or above: which Warfare Rule the game shows."""

from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from coach_world import sid
from draftiqe7.db.database import open_database
from draftiqe7.draft.warfare import NONE_SHOWN, OTHER, RuleList, WarfareRule
from draftiqe7.models.hero import NO_DATA
from draftiqe7.ui.live_view import Stage
from draftiqe7.ui.main_window import MainWindow
from test_advice_panel import screen  # noqa: F401

RULES = (WarfareRule("Sample One", "Decreases Evasion by 30%.", "Sample Season"),
         WarfareRule("Sample Two", "Sample words nobody knows.", "Sample Season"))


@pytest.fixture
def page(screen):  # noqa: F811
    page = screen().show(1080, 1880)
    page.show_live(True)
    page.warfare_rules = lambda: RuleList(RULES, "Sample Season")
    return page


def champion(page, league="champion"):
    page.draft = replace(page.draft, league=league)
    page.refresh()
    QApplication.processEvents()


def test_below_champion_nothing_is_asked(page):
    champion(page, "challenger")
    assert page.live.stage is not Stage.RULE and not page.live.rule_button.isVisible()


def test_the_rule_comes_before_the_pre_bans_and_stays_with_the_draft(page):
    champion(page)
    live = page.live
    assert live.stage is Stage.RULE and live.title.text() == "WARFARE RULE"
    assert [button.rule.name for button in live.rules] == [
        "Sample One", "Sample Two", NONE_SHOWN.name, OTHER.name]
    assert live.rules[0].words.text() == RULES[0].wording  # the game's own words
    assert not live.board.isVisible() and not page.search.isVisible()
    QTest.mouseClick(live.rules[0], Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert page.draft.warfare == RULES[0].shown and live.stage is Stage.CHOOSE
    assert live.title.text() == "YOUR PRE-BANS"
    assert live.rule_button.isVisible() and "Sample One" in live.rule_button.accessibleName()
    page.enter(sid(1))
    assert page.draft.warfare_rule == RULES[0].shown
    assert page._record(page.draft)["warfare"]["name"] == "Sample One"


def test_undo_takes_the_answer_back(page):
    champion(page)
    page.answer_rule(RULES[1].shown)
    assert page.live.undo_button.isEnabled()
    page.undo()
    assert page.live.stage is Stage.RULE and page.draft.warfare is None


def test_none_shown_is_an_answer_too(page):
    champion(page)
    page.answer_rule(NONE_SHOWN)
    assert page.live.stage is Stage.CHOOSE and not page.live.rule_button.isVisible()


def test_an_unknown_list_says_so_and_still_lets_the_player_go_on(page):
    page.warfare_rules = lambda: RuleList(unknown="The season's list has not been read yet.")
    champion(page)
    live = page.live
    assert [button.rule for button in live.rules] == [NONE_SHOWN, OTHER]
    assert live.rules_said.isVisible() and "not been read" in live.rules_said.text()


def test_the_rule_can_be_changed_during_the_draft(page):
    champion(page)
    page.answer_rule(RULES[0].shown)
    page.enter(sid(1))
    menu = page.live.rule_menu()
    chosen = {action.text(): action for action in menu.actions()}
    assert chosen["Sample One"].isChecked()
    chosen["Sample Two"].trigger()
    assert page.draft.warfare == RULES[1].shown and page.draft.pre_banned()



def test_every_basis_has_a_word_on_the_cards():
    from draftiqe7.coach.model import Basis
    from draftiqe7.ui.advice_panel import SHORT
    assert set(SHORT) == set(Basis)


def test_the_rules_are_explained_with_how_sure_they_are():
    from datetime import date
    from draftiqe7.ui.rules_dialog import BATTLE, RulesDialog, warfare_text
    listed = RuleList(RULES, "Sample Season", date(2026, 12, 1))
    dialog = RulesDialog(listed)
    said = dialog.battle.toPlainText()
    for word in ("Battle Frenzy", "Ban Protection", "Team Formation", "Protector's Punishment"):
        assert word in said
    assert "Not confirmed for today" in said and all(sure for _, _, sure in BATTLE)
    assert "Sample One" in dialog.warfare.toPlainText() and "2026-12-01" in warfare_text(listed)
    unknown = RulesDialog(RuleList(unknown="Nobody knows."))
    assert "Nobody knows." in unknown.warfare.toPlainText()


def test_a_mock_battle_says_its_battle_rules_in_live_and_bars_earlier_heroes(page):
    from draftiqe7.coach.model import Basis  # noqa: F401
    from draftiqe7.draft.mock_battle import BattleRules, Played, Room, Round
    first = Played(True, (sid(20),), (sid(1), sid(2)))
    room = Room().with_rules(BattleRules.LUNATIC_DRAFT) if hasattr(
        BattleRules, "LUNATIC_DRAFT") else Room().with_rules(list(BattleRules)[2])
    page.draft = replace(page.draft, mock=Round("m", replace(room, best_of=3), (first,)))
    page.refresh()
    page.advice_changed()
    QApplication.processEvents()
    said = page.live.room.accessibleName()
    assert "Lunatic Draft" in said and "Round 2" in said and "1 : 0" in said
    gone = {sid(1), sid(2), sid(20)}
    assert gone <= set(page.draft.barred())
    assert not gone & {suggestion.hero for suggestion in page.advice.suggestions}


def test_the_window_gives_the_draft_page_the_list_the_channel_holds(tmp_path):
    """Found on the owner's PC: the list was there, and the page never asked for it."""
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, NO_DATA, tmp_path)
    try:
        assert window.draft_page.warfare_rules == window.warfare_channel.current
        assert window.draft_page.warfare_rules().unknown  # nothing was read yet, and it says so
    finally:
        window.close()
        window.deleteLater()
        connection.close()
