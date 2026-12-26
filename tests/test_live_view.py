"""Live mode, used as a player would: one step at a time, by taps alone and by keys alone."""

import json
import re
from dataclasses import replace
from datetime import timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from coach_world import CATALOG, MINE, THEIRS, drafted, matches
from draftiqe7.coach.model import Basis, FightPlan, Plan, Point, Reason, Spot, StyleGuess
from draftiqe7.db.database import open_database
from draftiqe7.draft.choices import Target, next_target
from draftiqe7.draft.outcome import ANSWERS, answers_in, fitting, in_words, offered, usable
from draftiqe7.draft.state import Draft, Kind
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.roster import Playstyle
from draftiqe7.stats.rank import RankChoice, save_rank
from draftiqe7.ui import motion, theme
from draftiqe7.ui.advice_panel import View, headings
from draftiqe7.ui.live_parts import STEP_MS, THIRD
from draftiqe7.ui.live_view import CLOSE, GENERAL, Stage, in_order, step_of
from draftiqe7.ui.main_window import MainWindow
from stats_samples import TODAY, sid
from test_advice_panel import Screen
from test_advice_panel import begin as begin_with

LEFT = Qt.MouseButton.LeftButton
SIZES = [(1080, 1880), (1920, 1000), (1366, 700), (640, 960), (1000, 570), (620, 460)]


@pytest.fixture
def screen(tmp_path):
    made = []

    def make(**changes):
        made.append(Screen(tmp_path, **changes))
        return made[-1]
    yield make
    for one in made:
        one.close()


@pytest.fixture(autouse=True)
def plain_style(qt_app):  # before `text_size`, which makes it larger
    """These pages stand alone. A window of an earlier test leaves the app's style behind, which
    made the result depend on the order; with that style test_home_page.py looks at the page."""
    before, font = qt_app.styleSheet(), qt_app.font()
    plain = qt_app.font()
    plain.setPointSizeF(theme._WINDOWS)
    qt_app.setStyleSheet("")
    qt_app.setFont(plain)
    yield
    qt_app.setFont(font)
    qt_app.setStyleSheet(before)


@pytest.fixture(autouse=True)
def no_open_question(monkeypatch):
    def ask(*args, **kwargs):
        raise AssertionError(f"Unexpected question: {args[2]}")
    for kind in ("question", "warning", "information"):
        monkeypatch.setattr(QMessageBox, kind, ask)


def begin(page, draft):
    page._first_known = True  # as if it had been answered on the way
    begin_with(page, draft)


def settle(page):
    assert page.advice
    QApplication.processEvents()
    QApplication.processEvents()


def tap(page, part, pos=None):
    """Nobody taps faster than a double click means it."""
    page._since_entry.invalidate()
    assert part.isVisible() and part.isEnabled()
    if pos is None:
        QTest.mouseClick(part, LEFT)
    else:
        QTest.mouseClick(part, LEFT, pos=pos)
    settle(page)


def tap_in_list(page, row=0):
    tap(page, page.grid.viewport(), page.grid.visualRect(page.model.index(row)).center())


def press(page, *keys):
    """To whatever has the focus, as the keyboard does."""
    for key in keys:
        QTest.keyClick(QApplication.focusWidget(), key)
        settle(page)


def write(page, text):
    QTest.keyClicks(QApplication.focusWidget(), text)
    press(page, Qt.Key.Key_Return)


def titles(page):
    return page.live.step.title


def cards(page):
    return [card for card in page.live.board.cards if card.isVisible()]


# A whole draft

def test_a_whole_draft_with_taps_alone(screen):
    one = screen()
    page, seen, taps = one.show(1080, 1880), [], 0
    live = page.live
    assert page.live_on and live.isVisible() and not page._details.isVisible()
    while live.stage is not Stage.END:
        seen.append(titles(page))
        if live.stage is Stage.FIRST:
            tap(page, live.first[THEIRS])
        elif cards(page):
            tap(page, cards(page)[0])
        else:
            tap_in_list(page)
        taps += 1
    assert taps == 17 == len(page.draft.actions) + 1  # one for each hero, one for who begins
    assert seen == [
        *["YOUR PRE-BANS"] * 2, *["THEIR PRE-BANS"] * 2, "WHO PICKS FIRST?", "OPPONENT PICKS 1",
        "YOU PICK 2", "YOU PICK 1 MORE", "OPPONENT PICKS 2", "OPPONENT PICKS 1 MORE",
        "YOU PICK 2", "YOU PICK 1 MORE", "OPPONENT PICKS 2", "OPPONENT PICKS 1 MORE",
        "YOUR PICK", "BAN THIS", "WHOM DID THEY BAN?"]
    assert page.draft.finished and not page.draft.problems() and page.message.isHidden()
    assert titles(page) == "TEAM FORMATION" and not live.after.isVisible()  # the plan is there
    assert page.advice.fight.places and live.results["won"].isVisible()

    tap(page, live.results["lost"])
    assert titles(page) == "HOW DID IT GO?" and page.note.isVisible()
    tap(page, live.answers["misplayed"])
    QTest.keyClicks(page.note, "Too greedy")
    tap(page, live.next_button)
    (kept,) = one.drafts.history(one.me)
    assert (kept.result, kept.note) == ("lost", "Too greedy")
    assert answers_in(kept.record) == ("misplayed",)
    assert not page.draft.actions and titles(page) == "YOUR PRE-BANS"


def test_a_whole_draft_with_keys_alone(screen):
    one = screen()
    page = one.show(1080, 1880)
    page.window().activateWindow()
    page.search.setFocus()
    settle(page)
    write(page, "hero 20")
    write(page, "21")
    write(page, "22")
    write(page, "23")
    assert page.live.stage is Stage.FIRST
    press(page, Qt.Key.Key_O)
    write(page, "02")
    assert titles(page) == "YOU PICK 2"
    best = page.live.board.options[0].hero_id
    press(page, Qt.Key.Key_Down, Qt.Key.Key_Return)  # the best choice
    assert page.draft.picks(MINE) == (best,)
    second = page.live.board.options[1].hero_id
    press(page, Qt.Key.Key_Down, Qt.Key.Key_Right, Qt.Key.Key_Return)
    assert page.draft.picks(MINE) == (best, second)
    write(page, "24")
    write(page, "25")
    write(page, "30")
    write(page, "31")
    write(page, "26")
    write(page, "27")
    write(page, "32")
    assert titles(page) == "BAN THIS"
    write(page, "24")
    assert titles(page) == "WHOM DID THEY BAN?"
    press(page, Qt.Key.Key_Down, Qt.Key.Key_Return)
    assert page.live.stage is Stage.END
    press(page, Qt.Key.Key_Return)  # once too often: nothing is recorded
    assert page._result() is None
    press(page, Qt.Key.Key_W)
    QTest.keyClicks(QApplication.focusWidget(), "Well done")
    press(page, Qt.Key.Key_Return, Qt.Key.Key_Return)
    (kept,) = one.drafts.history(one.me)
    assert (kept.result, kept.note) == ("won", "Well done")
    assert QApplication.focusWidget() is page.search


@pytest.fixture(params=[1.0, 1.5], ids=["ordinary text", "large text"])
def text_size(request):
    app = QApplication.instance()
    before, font = app.font(), app.font()
    font.setPointSizeF(before.pointSizeF() * request.param)
    app.setFont(font)
    yield
    app.setFont(before)


@pytest.mark.parametrize("size", SIZES)
def test_every_step_fits_the_window(plain_style, text_size, screen, size):
    """Nothing is wider than the window, nothing lies on another part, and the step, Undo,
    both teams (or the plan with them) and the search field are always there."""
    page = screen().show(*size)
    live = page.live
    page.window().resize(*size)
    while True:
        settle(page)
        planned = live.stage is Stage.END and live.plan is not None
        parts = [live.teams[MINE], live.teams[THEIRS], live.band]
        if planned:  # in a small window the plan needs the height; it shows the heroes itself
            parts = [part for part in parts if part.isVisible()] + [live.fight, live.end]
            assert live.fight.isVisible()
        if live.stage is Stage.CHOOSE:
            parts.append(page.search)
            if live.board.isVisible():
                parts.append(live.board)
            if page.finding.isVisible():
                parts.append(page.grid)
            assert live.board.isVisible() or page.grid.isVisible()
        boxes = [part.rect().translated(part.mapTo(page, part.rect().topLeft())) for part in parts]
        for place, box in enumerate(boxes):
            assert page.rect().contains(box), (titles(page), parts[place], box)
            assert not any(box.intersects(other) for other in boxes[:place]), titles(page)
        assert live.undo_button.isVisible()
        for button in (live.style_button, live.details_button, live.undo_button):
            assert page.rect().contains(button.mapTo(page, button.rect().bottomRight()))
        if live.stage is Stage.END:
            break
        if live.stage is Stage.FIRST:
            page.answer_first(MINE)
        else:
            page.enter(page.model.items[0].hero.id)


# What to tap

def test_the_best_choice_is_large_and_the_others_say_when(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    first, *others = cards(page)
    assert first.option.tag == "Best pick" and page.live.board.word == "Or one of these"
    assert first.option.hero_id == page.advice.suggestions[0].hero and len(others) == 4
    assert first.width() * first.height() > 2 * others[0].width() * others[0].height()
    assert first.accessibleName().startswith("Best pick: Sample Hero 01")
    assert first.option.words == page.advice.suggestions[0].headline != ""


def advise(page, **changes):
    """The same advice with other words, as the coach may give them."""
    advice = replace(page.advice, **changes)
    page._advice = advice
    page.live.show_advice(advice)
    return advice


def test_a_card_shows_the_headline_and_at_most_a_word_more(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    first, second, *rest = page.advice.suggestions
    advise(page, close=True, plan=Plan(third=second.hero), suggestions=(
        replace(first, headline="Strong against Sample Hero 02", general=False),
        replace(second, headline="You still need a healer", general=True), *rest))
    one, two, *_ = page.live.board.options
    assert one.words == "Strong against Sample Hero 02" and one.marks == (CLOSE,)
    assert two.words == "You still need a healer" and two.marks == (THIRD, GENERAL)
    assert not re.search(r"[+−%]", one.words + two.words)


def test_the_hero_for_the_third_place_comes_at_the_third_tap(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=(20, 2, 21)))  # the second and third pick are due
    first, second, *_ = page.advice.suggestions
    advice = advise(page, plan=Plan(third=first.hero))
    assert [o.hero_id for o in page.live.board.options[:2]] == [second.hero, first.hero]
    assert page.live.step.note.startswith(f"After this, tap {page._heroes[first.hero].name}:")
    QTest.keyClick(page.search, Qt.Key.Key_1, Qt.KeyboardModifier.AltModifier)
    assert page.draft.picks(MINE) == (sid(20), second.hero)  # the number seen is the number meant
    settle(page)
    later = replace(page.advice, plan=advice.plan)
    assert in_order(later, page.draft)[0].hero == first.hero
    # and in a turn without the third place nothing is said about it
    assert in_order(advice, drafted(MINE)) == advice.suggestions


def test_the_final_ban_shows_all_who_can_be_banned(screen):
    page = screen().show(1080, 1880)
    picks = (20, 2, 21, 22, 23, 24, 25, 26, 27, 28)
    begin(page, drafted(MINE, picks=picks))
    theirs = page.draft.picks(THEIRS)
    shown = {option.hero_id for option in page.live.board.options}
    assert shown == {*theirs} - {theirs[2]}  # the third is protected
    assert not page.grid.isVisible()
    tap(page, cards(page)[-1])
    mine = page.draft.picks(MINE)
    assert titles(page) == "WHOM DID THEY BAN?"
    assert {o.hero_id for o in page.live.board.options} == {*mine} - {mine[2]}
    assert len({(card.width(), card.height()) for card in cards(page)}) <= 2  # all alike


def test_the_question_mark_explains_and_enters_nobody(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    card = cards(page)[1]
    tap(page, card.why)
    assert not page.draft.picks(MINE)
    assert page.live.reader.isVisible() and not page.live.board.isVisible()
    assert card.option.name in page.live.reader.toPlainText()
    press(page, Qt.Key.Key_Escape)
    assert page.live.board.isVisible()
    page.explain_marked()  # nobody is marked, so nothing opens
    meant = card.option.hero_id
    page.live.explain_number(2)
    tap(page, page.live.enter_button)
    assert page.draft.picks(MINE) == (meant,)


def test_why_a_hero_is_not_suggested_is_answered_here_too(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    page.search.setText("33")
    page.explain_marked()
    said = page.live.reader.toPlainText()
    assert "Sample Hero 33" in said and page._coach.about(page._situation(), sid(33))[1] in said
    assert not page.live.enter_button.isVisible()


def test_a_double_click_enters_one_hero(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    card = cards(page)[0]
    for click in (QTest.mouseClick, QTest.mouseDClick):
        click(card, LEFT)
        settle(page)
    assert len(page.draft.picks(MINE)) == 1


def test_the_last_ban_cannot_also_say_won(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2),)))
    card = cards(page)[0]
    QTest.mouseClick(card, LEFT)
    settle(page)
    assert page.live.stage is Stage.END
    where = page._pressed_at
    won = page.live.results["won"]
    QTest.mouseDClick(won, LEFT, pos=won.mapFromGlobal(where))
    assert page._result() is None


def test_typing_shows_the_matching_heroes_alone(screen):
    page = screen().show(1366, 700)
    begin(page, drafted(THEIRS, picks=(2,)))
    assert page.live.board.isVisible()
    QTest.keyClicks(page.search, "hero 1")
    assert not page.live.board.isVisible() and page.grid.isVisible()
    press(page, Qt.Key.Key_Escape)
    assert page.live.board.isVisible()


def test_own_picks_list_ready_heroes_and_a_name_finds_everybody(screen):
    page = screen(ready=[sid(n) for n in (5, 6, 7, 8, 9)]).show(1080, 1880)
    begin(page, drafted(MINE))
    assert [c.hero.id for c in page.model.items] == [sid(n) for n in (5, 6, 7, 8, 9)]
    page.search.setText("33")
    assert page.model.items[0].hero.id == sid(33)


def test_without_ready_heroes_it_says_what_helps(screen):
    one = screen(ready=())
    page, went = one.show(1080, 1880), []
    page.go.connect(went.append)
    begin(page, drafted(MINE))
    assert page.live.nothing.isVisible() and page.live.nothing_button.text() == "Open Heroes"
    tap(page, page.live.nothing_button)
    assert [where.value for where in went] == ["roster"]
    assert page.grid.isVisible()  # and any hero can still be entered


# Undo, corrections, unlisted heroes

def test_undo_takes_back_the_answer_who_begins(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE))  # the pre-bans are entered
    page._first_known = False
    page.refresh()
    tap(page, page.live.first[THEIRS])
    assert page.draft.first is THEIRS and titles(page) == "OPPONENT PICKS 1"
    tap(page, page.live.undo_button)
    assert page.live.stage is Stage.FIRST and len(page.draft.actions) == 4
    tap(page, page.live.first[MINE])
    assert page.draft.first is MINE and titles(page) == "YOUR PICK"
    tap_in_list(page)
    tap(page, page.live.undo_button)
    assert titles(page) == "YOUR PICK"  # answered, so it is not asked again


def test_skipped_pre_bans_still_ask_who_begins(screen):
    page = screen().show(1080, 1880)
    tap(page, page.live._also[page.skip_button])
    assert page.live.stage is Stage.FIRST
    tap(page, page.live.first[THEIRS])
    assert titles(page) == "OPPONENT PICKS 1"
    tap_in_list(page)
    assert len(page.draft.picks(THEIRS)) == 1 and page.message.isHidden()


def test_a_tap_on_a_team_corrects_that_hero(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    empty = page.live.teams[MINE].picks[1]
    assert not empty.isEnabled()  # an empty place says nothing and does nothing
    tap(page, page.live.teams[THEIRS].picks[0])
    assert titles(page) == "CHANGE THEIR PICK" and "Sample Hero 02" in page.live.step.hint
    QTest.keyClicks(page.search, "33")
    press(page, Qt.Key.Key_Return)
    assert page.draft.picks(THEIRS)[0] == sid(33) and titles(page) == "YOU PICK 2"
    tap(page, page.live.teams[MINE].picks[0])
    tap(page, page.live._also[page.cancel_button])
    assert titles(page) == "YOU PICK 2"
    tap(page, page.live.undo_button)
    assert page.draft.picks(THEIRS)[0] == sid(2)  # the correction, not the last pick


def test_a_hero_without_data_is_entered_by_name(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS))
    page.search.setFocus()
    QTest.keyClicks(page.search, "Brand New")
    tap(page, page.unlisted_button)
    assert page._name(page.draft.picks(THEIRS)[0]) == "Brand New"
    assert page.live.teams[THEIRS].picks[0].name == "Brand New"


def test_a_refused_step_says_why(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    assert not page.enter(sid(37))
    assert page.message.isVisible() and "pre-banned" in page.message.text()


# Details, and what is shared with it

def test_details_and_back_keep_everything(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    QTest.keyClicks(page.search, "3")
    tap(page, page.live.details_button)
    assert page._details.isVisible() and not page.live.isVisible()
    assert page.search.text() == "3" and page.search.isVisible() and page.grid.isVisible()
    assert page.centre.isAncestorOf(page.search) and page.centre.isAncestorOf(page.message)
    page.search.clear()
    settle(page)
    assert page.panel.cards[0].isVisible()
    page.element_filter.setCurrentIndex(1)  # it can be seen in Live mode too, and stays
    tap(page, page.live_button)
    assert page.live.isVisible() and page.live.isAncestorOf(page.search)
    assert page.live.isAncestorOf(page.note) and cards(page)
    assert page.element_filter.currentIndex() == 1 and page.element_filter.isVisible()


def test_a_new_draft_begins_live_and_an_old_one_opens_in_details(screen, monkeypatch):
    one = screen()
    page = one.show(1080, 1880)
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    page._set_result("lost")
    page.answer_after("wrong_ban")
    page.show_live(False)
    page.end_draft()
    assert page.live_on
    dialog = page.history_dialog()
    assert "Wrong ban" in dialog._drawn[dialog.entries[0].id][0]
    assert one.drafts.reopen(one.me, dialog.entries[0].id)
    page.show_reopened()
    assert not page.live_on and page.went == ("wrong_ban",) and page.draft.finished
    page.undo()
    assert page.enter(sid(4))
    page.end_draft()
    (kept,) = one.drafts.history(one.me)
    assert answers_in(kept.record) == ("wrong_ban",)
    assert Draft.read(kept.record, page._known_rules).chosen(Kind.FINAL_BAN, THEIRS) == (sid(4),)


def test_what_was_answered_survives_a_restart_and_goes_with_the_result(screen):
    one = screen()
    page = one.show(1080, 1880)
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    page._set_result("lost")
    page.answer_after("unlucky")
    page.answer_after("misplayed")
    assert page.went == ("misplayed", "unlucky")
    page.show_profile(one.me)
    assert page.went == ("misplayed", "unlucky")
    assert page.live.answers["unlucky"].isChecked()
    page._set_result(None)
    assert page.went == ()


def test_answers_that_cannot_be_read_are_left_out():
    for record in ("{", "[]", "null", '{"went": 3}', '{"went": "unlucky"}', '{"went": [1, []]}'):
        assert answers_in(record) == ()
    assert usable(["unlucky", "other", "misplayed", "unlucky"]) == ("misplayed", "unlucky")
    assert in_words(["bad_draft"]) == ANSWERS["bad_draft"]
    assert answers_in(json.dumps({"went": ["wrong_ban"]})) == ("wrong_ban",)


# Whose figures, playstyle, movement

def test_the_top_players_matches_are_used_by_themselves(screen, tmp_path):
    one = screen(entries=(), stats=matches(tmp_path, enemies={(20, 2): (2_000, 0.55, 0.08)}))
    save_rank(one.settings, one.me, RankChoice(chosen="gold"))
    page = one.show(1080, 1880)
    # My third place, where it cannot be banned: before that, the coach waits with it.
    begin(page, drafted(THEIRS, picks=(2, 3, 4, 21, 22)))
    assert [o.hero_id for o in page.live.board.options][0] == sid(20)
    assert "top players" in page.live.foot.text() and "2" in page.live.foot.text()
    page._choose_group(None)  # the league alone, chosen by hand
    assert page.group == "gold" and page.advice is not None
    page.advice_changed()
    assert page.group == "gold"  # and it stays so
    page._choose_group("top")
    page.advice_changed()
    assert page.group == "top"


def test_the_line_below_says_when_the_figures_are_old(screen, tmp_path):
    for days, said in ((0, "until"), (6, "Update overdue"), (300, "not used")):
        stats = matches(tmp_path, today=TODAY + timedelta(days=days))
        page = screen(stats=stats).show(1080, 1880)
        assert said in page.live.foot.text(), days
        assert ("overdue" in page.live.foot.text()) is (days == 6)


@pytest.fixture
def window(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, CATALOG, tmp_path)
    window.resize(1080, 1880)
    window.show_page(window.draft_page)
    window.show()
    QApplication.processEvents()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def test_the_picture_for_a_report_hides_the_note(window):
    page = window.draft_page
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    page._set_result("won")
    page.note.setText("planted secret")
    settle(page)
    assert page.note.isVisible()
    spot = page.note.mapTo(window, page.note.rect().center())
    assert window.screenshot().toImage().pixelColor(spot).name() == "#808080"


def test_the_playstyle_is_in_view_and_changed_from_here(window):
    page = window.draft_page
    assert page.live.style_button.text() == "Choose a playstyle"
    menu = page.live.style_menu()
    next(a for a in menu.actions() if a.text() == "Control").trigger()
    assert page.live.style_button.text() == "Playstyle: Control"
    assert window._repo.playstyles(window.current_profile_id()) == {Playstyle.CONTROL}


def test_several_playstyles_are_ticked_one_after_the_other(window):
    """The menu stays open, and choosing one leaves the others as they are."""
    page = window.draft_page
    menu = page.live.style_menu()
    menu.popup(page.mapToGlobal(page.rect().center()))
    ticks = {action.text(): action for action in menu.actions()}
    for name in ("Control", "Flexible", "Standard"):
        QTest.mouseClick(menu, LEFT, pos=menu.actionGeometry(ticks[name]).center())
        assert menu.isVisible() and ticks[name].isChecked()
    menu.setActiveAction(ticks["Standard"])
    QTest.keyClick(menu, Qt.Key.Key_Space)
    assert menu.isVisible() and not ticks["Standard"].isChecked()
    menu.close()
    assert page.playstyles == {Playstyle.CONTROL, Playstyle.FLEXIBLE}
    assert window._repo.playstyles(window.current_profile_id()) == page.playstyles
    assert page.live.style_button.text() == "Playstyle: Control +1"


def test_movement_is_short_and_stops_when_switched_off(screen, monkeypatch):
    page = screen().show(1080, 1880)
    begin(page, drafted(THEIRS, picks=(2,)))
    card = cards(page)[0]
    assert STEP_MS < 200 and card._come.duration() < 200
    assert page.live.title._move.duration() < 200
    QTest.qWait(300)
    monkeypatch.setenv(motion.REDUCED, "1")
    page.enter(sid(1))
    settle(page)
    moving = [blend for blend in page.live.findChildren(motion.Blend)
              if blend.state() == motion.Blend.State.Running and blend.duration() == STEP_MS]
    assert not moving and cards(page)[0]._come.value == 1


def test_the_words_for_a_step_need_no_screen():
    draft = drafted(MINE, picks=(1, 2, 3))
    step = step_of(draft, next_target(draft), str, plan=Plan(fixed=("a", "b")))
    assert (step.title, step.side) == ("YOU PICK 2", MINE)
    assert "third pick" in step.note and "Ban Protection" in step.note  # what to tap now comes before what cannot be banned
    later = drafted(MINE, picks=range(1, 8))
    assert "a, b" in step_of(later, next_target(later), str, plan=Plan(fixed=("a", "b"))).note
    assert step_of(draft, Target(Kind.PICK, THEIRS, 5), str).title == "CHANGE THEIR PICK"
    assert step_of(draft, None, str).title == "WON OR LOST?"
    assert step_of(draft, None, str, result="won").title == "HOW DID IT GO?"


def test_a_reason_without_a_brief_is_shown_in_full(screen):
    page = screen().show(640, 960)
    begin(page, drafted(THEIRS, picks=(2,)))
    first, *rest = page.advice.suggestions
    advise(page, suggestions=(replace(  # and without a headline a reason stands in for it
        first, headline="", reasons=(Reason(Basis.FACT, "It stands."),)), *rest))
    assert page.live.board.options[0].words == "It stands."


# The playstyle in the words, reasons, their playstyle

def test_the_heading_names_the_playstyles():
    assert headings(Kind.PICK, ()) == ("Best pick",)
    assert headings(Kind.PRE_BAN, ("Control",))[0] == "Best pre-ban for Control"
    assert headings(Kind.FINAL_BAN, ("Control",))[0] == "Ban this: best for Control"
    assert headings(Kind.PICK, ("A", "B", "C")) == (
        "Best pick for A, B and C", "Best pick for your styles", "Best pick")
    assert headings(Kind.PICK, ("A",), many=True)[0] == "Best picks for A"
    assert headings(Kind.FINAL_BAN, ("A",), many=True)[0] == "Best bans for A"


def test_the_best_choice_is_called_after_the_playstyle_everywhere(screen):
    page = screen().show(1080, 1880)
    page.toggle_playstyle(Playstyle.AGGRESSIVE_TEMPO)
    begin(page, drafted(THEIRS, picks=(2,)))
    assert page.live.board.options[0].tag == "Best pick for Aggressive / tempo"
    assert [o.tag for o in page.live.board.options[1:3]] == ["2", "3"]
    page.show_live(False)
    settle(page)
    assert page.panel.title.text().startswith("Best picks for Aggressive / tempo")


def reasoned(page, **entered):
    """Advice with a reason for some heroes, by their number."""
    return advise(page, entered={sid(int(n[1:])): why for n, why in entered.items()})


def test_every_hero_in_the_rows_has_its_reason(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    height = page.live.teams[MINE].height()
    empty = page.live.teams[THEIRS].picks[4].geometry()
    banned = page.draft.chosen(Kind.PRE_BAN, MINE)[0]
    reasoned(page, h20="Moves first", h2="Probably: often picked first",
             **{f"h{banned.split(':')[1]}": "Often banned"})
    mine, theirs = page.live.teams[MINE], page.live.teams[THEIRS]
    assert mine.picks[0].talks and mine.picks[0].why == "Moves first"
    assert "Moves first" in mine.picks[0].accessibleName()
    assert mine.pre_bans[0].why == "Often banned" and mine.pre_bans[0].talks
    assert theirs.picks[0].why == "Probably: often picked first"
    assert theirs.picks[1].why == ""  # nothing is known, so nothing is said
    # and nothing moved because of it
    assert mine.height() == height and theirs.picks[4].geometry() == empty


def test_in_a_small_window_a_tap_on_the_hero_says_why(screen):
    page = screen().show(640, 960)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    reasoned(page, h2="Probably: strong against your team")
    face = page.live.teams[THEIRS].picks[0]
    assert not face.talks
    said = page._advice
    page._coach.advise = lambda situation: replace(said, target=situation.target)
    tap(page, face)
    assert page.live.note.isVisible()
    assert page.live.note.text() == "Why Sample Hero 02? Probably: strong against your team"
    tap(page, page.live._also[page.cancel_button])
    assert titles(page) == "YOU PICK 2" and "Why" not in page.live.note.text()


GUESS = StyleGuess((Playstyle.CONTROL,), "Looks like Control", Confidence.MEDIUM,
                   (Point(sid(2), "stuns all enemies", True, "Third skill"),))


@pytest.mark.parametrize("size", SIZES[:4])
def test_the_line_about_their_playstyle_has_its_own_room(text_size, screen, size):
    page = screen().show(*size)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    advise(page, their_style=GUESS)
    row = page.live.teams[THEIRS]
    assert row.guess.isVisible() and row.guess.height() >= row.guess.fontMetrics().height()
    assert row.guess.width() >= row.guess.width_for()
    assert not any(row.guess.geometry().intersects(f.geometry()) for f in row.picks)


def test_their_playstyle_stands_beside_them_and_a_tap_says_why(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    guess = page.live.teams[THEIRS].guess
    assert not guess.isVisible()
    advise(page, their_style=GUESS)
    assert guess.isVisible() and guess.text() == "Looks like Control, probably"
    assert not page.live.teams[MINE].guess.isVisible()
    tap(page, guess)
    said = page.live.reader.toPlainText()
    assert "Sample Hero 02" in said and "stuns all enemies" in said and "Third skill" in said
    assert not page.live.enter_button.isVisible() and page.draft.picks(MINE) == (sid(20),)
    press(page, Qt.Key.Key_Escape)
    assert page.live.board.isVisible() and QApplication.focusWidget() is page.search
    tap(page, guess)
    tap(page, guess)
    assert page.live.board.isVisible()


# The plan for the fight

PLACED = ((Spot.FRONT, Point(sid(1), "takes hits for the others", True, "Second skill")),
          (Spot.TOP, Point(sid(4), "")), (Spot.BOTTOM, Point(sid(5), "")),
          (Spot.BACK, Point(sid(8), "healers stand at the back")))
FIGHT = FightPlan(
    PLACED, Point(sid(3), "Sample Hero 03 hits everybody.", True, "Third skill"),
    Point(sid(6), "Sample Hero 06 heals them."), (Point(sid(7), "Sample Hero 07 strikes back."),),
    "Sample Hero 01 probably moves first.", (Point(sid(9), "Every buff makes this one faster."),))


def finish(page, fight=FIGHT):
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    real = page._coach.advise
    page._coach.advise = lambda situation: replace(
        real(situation), fight=fight if situation.draft.finished else None)
    page.refresh()
    settle(page)


@pytest.mark.parametrize("size", SIZES)
def test_the_plan_comes_after_the_bans_and_before_the_result(text_size, screen, size):
    page = screen().show(*size)
    page.window().resize(*size)
    finish(page)
    live = page.live
    assert titles(page) == "TEAM FORMATION" and live.fight.isVisible()
    assert not live.next_button.isVisible() and not live.lineup.isVisible()
    boxes = [part.rect().translated(part.mapTo(page, part.rect().topLeft()))
             for part in (live.band, live.fight, *live.results.values())]
    for place, box in enumerate(boxes):
        assert page.rect().contains(box), (place, box)
        assert not any(box.intersects(other) for other in boxes[:place])
    # every line can be read, by scrolling at the most, and none lies on another
    lines = [line.geometry() for line in live.fight.lines]
    assert len(lines) == 5
    body = live.fight.widget()
    for place, line in enumerate(lines):
        assert body.rect().contains(line)
        assert not any(line.intersects(other) for other in lines[:place])
        assert not line.intersects(live.fight.formation.geometry())
    assert live.fight.horizontalScrollBar().maximum() == 0
    tap(page, live.results["won"])
    assert titles(page) == "HOW DID IT GO?" and not live.fight.isVisible()
    assert live.next_button.isVisible()
    tap(page, live.results["won"])  # taken back: the plan is there again
    assert titles(page) == "TEAM FORMATION" and live.fight.isVisible()


@pytest.mark.parametrize("size", [(1080, 1814), (1908, 974), (1354, 702)])
def test_the_plan_needs_no_scrolling_on_the_usual_screens(screen, size):
    page = screen().show(*size)
    finish(page)
    assert page.live.fight.verticalScrollBar().maximum() == 0


def test_the_plan_names_places_and_says_what_is_only_a_habit(screen):
    page = screen().show(1080, 1880)
    finish(page)
    fight = page.live.fight
    boxes = fight.formation.boxes()
    assert boxes[Spot.BACK].right() < boxes[Spot.TOP].left() < boxes[Spot.FRONT].left()
    assert boxes[Spot.TOP].bottom() < boxes[Spot.BOTTOM].top()
    assert "Front Sample Hero 01" in fight.formation.accessibleName()
    assert [line.line.caption for line in fight.lines] == [
        "Danger", "Go for first", "Leave alone at first", "Your start", "Careful"]
    tap(page, fight.lines[0])
    said = page.live.reader.toPlainText()
    assert "Third skill" in said and "no skill asks for it" in said and not fight.isVisible()
    press(page, Qt.Key.Key_Escape)
    assert fight.isVisible()
    press(page, Qt.Key.Key_L)
    assert page._result() == "lost"


@pytest.mark.parametrize("fight, title, shown", [
    (None, "WON OR LOST?", False), (FightPlan(), "WON OR LOST?", False),
    (FightPlan(places=PLACED), "TEAM FORMATION", True),
    (FightPlan(start="Somebody moves first."), "HOW TO PLAY IT", True)])
def test_an_empty_part_of_the_plan_is_left_out(screen, fight, title, shown):
    page = screen().show(1080, 1880)
    finish(page, fight)
    assert titles(page) == title and page.live.fight.isVisible() is shown
    assert page.live.next_button.isVisible() is not shown
    if shown:
        assert page.live.fight.formation.isVisible() is bool(fight.places)
        assert len([line for line in page.live.fight.lines if line.isVisible()]) == bool(
            fight.start)


@pytest.mark.parametrize("size", [
    (1080, 1880), (1260, 700), (2400, 1200), (3400, 1300), (700, 900)])
def test_details_show_the_same_plan_also_for_an_old_draft(screen, size):
    one = screen()
    page = one.show(*size)
    finish(page)
    page._set_result("won")
    page.end_draft()
    (old,) = one.drafts.history(one.me)
    assert one.drafts.reopen(one.me, old.id)
    page.show_reopened()
    settle(page)
    assert not page.live_on and page.panel.reader.isVisible()
    said = page.panel.reader.toPlainText()
    for part in ("Team Formation", "Front", "healers stand at the back", "Habit",
                 "How to play it", "Danger", "Sample Hero 03 hits everybody.", "Third skill"):
        assert part in said, part
    assert page.panel.buttons[View.WHY].accessibleName() == "Plan for the fight"
    QTest.mouseClick(page.panel.buttons[View.TEAM], LEFT)
    settle(page)
    assert "How the draft went" in page.panel.reader.toPlainText()
    page.undo()
    settle(page)
    assert "Team Formation" not in page.panel.reader.toPlainText()
    assert page.panel.buttons[View.WHY].accessibleName() == "Why"


# After the battle

def test_a_win_is_asked_what_went_well_and_a_loss_what_did_not(screen):
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    live = page.live

    def asked():
        return [button.text() for button in live.answers.values() if button.isVisible()]
    tap(page, live.results["won"])
    assert asked() == ["Good draft", "Good ban", "Played well", "Lucky"]
    tap(page, live.answers["good_draft"])
    tap(page, live.answers["lucky"])
    assert page.went == ("good_draft", "lucky") and page.note.isVisible()
    tap(page, live.results["lost"])  # it was a loss after all
    assert asked() == ["Good draft, I misplayed", "Bad draft", "Wrong ban", "Unlucky"]
    assert page.went == ()


def test_what_a_win_was_answered_before_stays_in_view(screen):
    assert offered("won", ("unlucky",))[-1] == "unlucky"
    assert fitting(("unlucky", "lucky"), "won") == ("lucky",) and offered(None, ()) == ()
    page = screen().show(1080, 1880)
    begin(page, drafted(MINE, picks=range(1, 11), final=((MINE, 2), (THEIRS, 1))))
    page._set_result("won")
    page.answer_after("unlucky")  # as a win could be answered until 0.10
    seen = [button for button in page.live.answers.values() if button.isVisible()]
    settle(page)
    assert len(seen) == 5 and page.live.answers["unlucky"].isChecked()
    assert not any(a.geometry().intersects(b.geometry()) for a in seen for b in seen if a is not b)


# Element and class

def choose(page, box, index):
    box.setCurrentIndex(index)
    box.activated.emit(index)
    settle(page)


def test_element_and_class_narrow_the_list_and_stay_for_the_draft(screen):
    page = screen().show(1366, 700)
    begin(page, drafted(THEIRS))
    assert page.element_filter.isVisible() and page.class_filter.isVisible()
    choose(page, page.element_filter, 1)
    wanted = page.element_filter.currentData()
    assert page.model.items and all(c.hero.element == wanted for c in page.model.items)
    tap_in_list(page)
    # The next step begins with the suggestions, however long the filter stays.
    assert page.element_filter.currentData() == wanted and page.live.board.isVisible()
    choose(page, page.class_filter, 1)
    assert page.grid.isVisible() and not page.live.board.isVisible()
    page.search.setText("hero 1")  # a name finds everybody
    assert {c.hero.element for c in page.model.items} != {wanted}
    page.search.clear()
    tap(page, page.show_all_button)  # one tap, and everything is back
    assert page.live.board.isVisible() and not page.filtered
    assert not page.show_all_button.isVisible()
    choose(page, page.element_filter, 1)
    page._begin_anew()
    assert not page.filtered


@pytest.mark.parametrize("size", SIZES)
def test_the_filters_stand_beside_the_search_field(screen, size):
    page = screen().show(*size)
    begin(page, drafted(THEIRS))
    choose(page, page.element_filter, 1)
    for part in (*page.filter_boxes, page.show_all_button):
        box = part.rect().translated(part.mapTo(page, part.rect().topLeft()))
        assert part.isVisible() and page.rect().contains(box)
        assert box.left() >= page.search.mapTo(page, page.search.rect().topRight()).x()
        assert abs(box.center().y() - page.search.mapTo(page, page.search.rect().center()).y()) < 4
    page.show_live(False)
    settle(page)
    assert page.centre.isAncestorOf(page.element_filter) and page.element_filter.isVisible()


def test_tab_leads_from_the_search_field_to_the_filters_and_the_best_choice(screen):
    page = screen().show(1080, 1880)
    page.window().activateWindow()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.search.setFocus()
    met = []
    for _ in range(3):
        press(page, Qt.Key.Key_Tab)
        met.append(QApplication.focusWidget())
    assert met == [page.element_filter, page.class_filter, page.live.board.cards[0]]


def test_details_say_why_a_hero_is_there(screen):
    page = screen().show(1260, 700)
    page.show_live(False)
    begin(page, drafted(MINE, picks=(20, 2, 21)))
    banned = page.draft.chosen(Kind.PRE_BAN, THEIRS)[0]
    real = page._coach.advise
    page._coach.advise = lambda situation: replace(real(situation), entered={
        sid(2): "Probably: often picked first", banned: "Probably: often banned"},
        their_style=GUESS)
    page.refresh()
    settle(page)
    slot = page.slots[Kind.PICK, THEIRS, 0]
    assert "often picked first" in slot.accessibleName() and "often picked" in slot.toolTip()
    page.panel.choose(0)
    QTest.mouseClick(page.panel.buttons[View.ENEMY], LEFT)
    settle(page)
    said = page.panel.reader.toPlainText()
    assert "Looks like Control, probably" in said and "stuns all enemies" in said
    tap(page, page.slots[Kind.PRE_BAN, THEIRS, 0])
    assert "Probably: often banned." in page.panel.message.text()
